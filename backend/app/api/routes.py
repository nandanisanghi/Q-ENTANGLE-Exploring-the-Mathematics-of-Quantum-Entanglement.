"""REST API. All heavy numerical work happens in services / quantum modules."""

from __future__ import annotations

from typing import Any

import numpy as np
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import __version__
from app.core import resources
from app.core.errors import ValidationFailure
from app.core.serialize import complex_vector, to_jsonable
from app.database.session import get_db
from app.models.entities import DiscoveryCandidate, DiscoveryJob, EntanglementAnalysis, Experiment, QuantumState, VerificationReport
from app.quantum import core, qiskit_bridge
from app.quantum import tensor_network as TN
from app.quantum.classification.catalogue import CATALOGUE
from app.quantum.discovery.engine import DEFAULT_WEIGHTS, SCORE_DEFINITIONS
from app.quantum.discovery.strategies import STRATEGIES
from app.quantum.noise.channels import CHANNEL_INFO
from app.quantum.state_generation.circuits import SUPPORTED_GATES
from app.quantum.state_generation.families import FAMILIES
from app.schemas import requests as R
from app.services import (
    analysis_service,
    discovery_service,
    experiment_service,
    settings_service,
    state_service,
    verification_service,
)

router = APIRouter(prefix="/api")


# ---------------------------------------------------------------- meta / health
@router.get("/health", tags=["meta"])
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    return {"status": "ok", "version": __version__, "database": "ok"}


@router.get("/meta", tags=["meta"])
def meta() -> dict[str, Any]:
    s = settings_service.effective_settings()
    return {
        "version": __version__,
        "families": FAMILIES,
        "gates": SUPPORTED_GATES,
        "noise_channels": CHANNEL_INFO,
        "discovery_strategies": list(STRATEGIES),
        "default_weights": DEFAULT_WEIGHTS,
        "score_definitions": SCORE_DEFINITIONS,
        "catalogue": [e.as_dict() for e in CATALOGUE],
        "limits": {"max_qubits_statevector": s["max_qubits_statevector"], "max_qubits_density": s["max_qubits_density"],
                   "memory_budget_mb": s["memory_budget_mb"], "max_discovery_qubits": discovery_service.MAX_DISCOVERY_QUBITS},
        "tolerance": s["tolerance"],
        "independent_libraries": {"qiskit": qiskit_bridge.version(), "quimb": TN.quimb_available(),
                                  "qutip": _qutip_version()},
        "memory_estimates": [resources.estimate(n, "statevector").as_dict() for n in (4, 8, 12, 16, 20)]
        + [resources.estimate(n, "density").as_dict() for n in (4, 6, 8, 10)],
    }


def _qutip_version() -> str | None:
    try:
        import qutip

        return str(qutip.__version__)
    except Exception:
        return None


@router.get("/dashboard", tags=["meta"])
def dashboard(db: Session = Depends(get_db)) -> dict[str, Any]:
    fam = db.execute(select(QuantumState.family, func.count()).group_by(QuantumState.family)).all()
    src = db.execute(select(QuantumState.source, func.count()).group_by(QuantumState.source)).all()
    analyzed = db.scalar(select(func.count(func.distinct(EntanglementAnalysis.state_id)))) or 0
    cand_rows = db.execute(select(DiscoveryCandidate.verification_status, func.count())
                           .where(DiscoveryCandidate.accepted.is_(True)).group_by(DiscoveryCandidate.verification_status)).all()
    cls_rows = db.execute(select(DiscoveryCandidate.classification_status, func.count())
                          .where(DiscoveryCandidate.accepted.is_(True)).group_by(DiscoveryCandidate.classification_status)).all()
    verified = sum(c for s, c in cand_rows if s in ("verified_analytically", "verified_numerically"))
    total_cands = sum(c for _, c in cand_rows)
    states = db.scalars(select(QuantumState).order_by(QuantumState.created_at.desc()).limit(400)).all()
    ent_by_family: dict[str, list[float]] = {}
    for s in states:
        if s.signature_summary:
            ent_by_family.setdefault(s.family, []).append(s.signature_summary.get("mean_entropy", 0.0))
    jobs = db.scalars(select(DiscoveryJob).order_by(DiscoveryJob.created_at.desc()).limit(10)).all()
    recent = experiment_service.list_experiments(db, limit=8)
    activity = db.execute(select(func.date(DiscoveryCandidate.created_at), func.count())
                          .group_by(func.date(DiscoveryCandidate.created_at))).all()
    return to_jsonable({
        "total_states": sum(int(c) for _, c in fam),
        "analyzed_states": int(analyzed),
        "candidates_total": int(total_cands),
        "verified_candidates": int(verified),
        "unverified_candidates": int(total_cands - verified),
        "rejected_candidates": int(db.scalar(select(func.count()).where(DiscoveryCandidate.accepted.is_(False))) or 0),
        "experiment_count": int(db.scalar(select(func.count(Experiment.id))) or 0),
        "experiments_by_type": experiment_service.stats(db),
        "verification_checks": verification_service.counts(db),
        "family_distribution": [{"family": f, "count": int(c)} for f, c in fam],
        "source_distribution": [{"source": f, "count": int(c)} for f, c in src],
        "classification_distribution": [{"status": f, "count": int(c)} for f, c in cls_rows],
        "entanglement_by_family": [{"family": f, "mean_entropy": float(np.mean(v)), "states": len(v)} for f, v in ent_by_family.items()],
        "recent_experiments": recent,
        "recent_jobs": [discovery_service.serialize_job(j, db=db) for j in jobs],
        "discovery_activity": [{"date": str(row[0]), "candidates": int(str(row[1]))} for row in activity],
    })


# ---------------------------------------------------------------- states
@router.post("/states/generate", tags=["states"])
def generate_state(req: R.GenerateStateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    gs, st = state_service.generate(db, req.family, req.num_qubits, req.params, req.seed, req.name, req.save)
    if st is not None:
        return state_service.serialize(st, gs.vector, include_vector=gs.num_qubits <= 10)
    return {"saved": False, "family": gs.family, "qubit_count": gs.num_qubits, "vector": complex_vector(gs.vector),
            "circuit": gs.circuit.as_dict() if gs.circuit else None}


@router.post("/states/upload", tags=["states"])
def upload_state(req: R.UploadStateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if (req.amplitudes is None) == (req.circuit is None):
        raise ValidationFailure("provide exactly one of 'amplitudes' or 'circuit'")
    if req.amplitudes is not None:
        if any(len(a) != 2 for a in req.amplitudes):
            raise ValidationFailure("amplitudes must be [re, im] pairs")
        n = core.num_qubits_from_dim(len(req.amplitudes))
        resources.check_statevector(n)
        gs, st = state_service.generate(db, "custom", n, {"amplitudes": req.amplitudes, "normalize": req.normalize}, None, req.name)
    else:
        gs, st = state_service.generate(db, "circuit", None, {"circuit": req.circuit}, None, req.name)
    assert st is not None
    st.source = "upload"
    db.commit()
    return state_service.serialize(st, gs.vector, include_vector=gs.num_qubits <= 10)


@router.get("/states", tags=["states"])
def list_states(q: str | None = None, family: str | None = None, source: str | None = None, qubits: int | None = None,
                limit: int = Query(100, le=500), offset: int = 0, db: Session = Depends(get_db)) -> dict[str, Any]:
    return state_service.list_states(db, q, family, source, qubits, limit, offset)


@router.get("/states/{state_id}", tags=["states"])
def get_state(state_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    d = state_service.serialize(st, psi, include_vector=st.qubit_count <= 12)
    d["validation"] = {"norm_squared": core.norm_squared(psi), "normalized": core.is_normalized(psi, 1e-9),
                       "dimension": int(psi.size), "dimension_ok": psi.size == 2**st.qubit_count, "tolerance": 1e-9}
    return d


@router.delete("/states/{state_id}", tags=["states"])
def delete_state(state_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    state_service.delete_state(db, state_id)
    return {"deleted": state_id}


@router.get("/states/{state_id}/density-matrix", tags=["states"])
def density_matrix(state_id: str, subsystem: str | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    n = st.qubit_count
    sub = [int(x) for x in subsystem.split(",")] if subsystem else list(range(n))
    if len(sub) > 6:
        raise ValidationFailure("density matrix display limited to 6 qubits; choose a subsystem")
    rho = core.ket_to_dm(psi) if len(sub) == n else core.reduced_dm_pure(psi, sub, n)
    return to_jsonable({"state_id": st.id, "subsystem": sub, "dimension": rho.shape[0], "matrix": rho,
                        "checks": core.density_checks(rho, 1e-9)})


@router.get("/states/{state_id}/signature", tags=["analysis"])
def state_signature(state_id: str, geometric: bool = True, db: Session = Depends(get_db)) -> dict[str, Any]:
    return analysis_service.signature(db, state_id, geometric)


@router.get("/states/{state_id}/analyses", tags=["analysis"])
def state_analyses(state_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.scalars(select(EntanglementAnalysis).where(EntanglementAnalysis.state_id == state_id)
                      .order_by(EntanglementAnalysis.created_at.desc()).limit(200)).all()
    return [{"id": r.id, "metric_name": r.metric_name, "subsystem_partition": r.subsystem_partition, "result": r.result,
             "numerical_tolerance": r.numerical_tolerance, "method": r.method, "created_at": r.created_at.isoformat()} for r in rows]


# ---------------------------------------------------------------- analysis
@router.post("/analysis/entanglement", tags=["analysis"])
def analysis_entanglement(req: R.EntanglementRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return analysis_service.analyze(db, req.state_id, req.subsystem, req.metrics, req.subsystem_b)


@router.post("/analysis/bipartitions", tags=["analysis"])
def analysis_bipartitions(req: R.StateIdRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return analysis_service.bipartitions(db, req.state_id)


@router.post("/analysis/equivalence", tags=["classification"])
def analysis_equivalence(req: R.EquivalenceRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return analysis_service.equivalence(db, req.state_a, req.state_b, req.allow_permutations, req.lu_optimization)


@router.post("/analysis/classify", tags=["classification"])
def analysis_classify(req: R.StateIdRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return analysis_service.classify(db, req.state_id)


@router.post("/analysis/tensor-network", tags=["analysis"])
def analysis_tensor_network(req: R.TensorNetworkRequest) -> dict[str, Any]:
    return analysis_service.tensor_network(req.circuit, req.max_bond, req.cutoff)


@router.get("/catalogue", tags=["classification"])
def catalogue() -> list[dict[str, Any]]:
    return [e.as_dict() for e in CATALOGUE]


# ---------------------------------------------------------------- discovery
@router.post("/discovery/start", tags=["discovery"])
def discovery_start(req: R.DiscoveryStartRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = req.model_dump(exclude={"name"}, exclude_none=True)
    job = discovery_service.start(db, req.name, cfg)
    return discovery_service.serialize_job(job, db=db)


@router.get("/discovery", tags=["discovery"])
def discovery_jobs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return discovery_service.list_jobs(db)


@router.get("/discovery/{job_id}", tags=["discovery"])
def discovery_job(job_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return discovery_service.serialize_job(discovery_service.get_job(db, job_id), db=db)


@router.post("/discovery/{job_id}/stop", tags=["discovery"])
def discovery_stop(job_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return discovery_service.serialize_job(discovery_service.stop(db, job_id), db=db)


@router.get("/discovery/{job_id}/candidates", tags=["discovery"])
def discovery_candidates(job_id: str, include_rejected: bool = True, sort: str = "score",
                         db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return discovery_service.candidates(db, job_id, include_rejected, sort)


@router.post("/discovery/{job_id}/rerank", tags=["discovery"])
def discovery_rerank(job_id: str, req: R.RerankRequest, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return discovery_service.rerank(db, job_id, req.weights)


@router.post("/discovery/{job_id}/export", tags=["discovery"])
def discovery_export(job_id: str, format: str = "json", db: Session = Depends(get_db)) -> Response:
    if format not in ("json", "csv"):
        raise ValidationFailure("format must be json or csv")
    body, mime = discovery_service.export(db, job_id, format)
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="discovery_{job_id}.{format}"'})


@router.delete("/discovery/{job_id}", tags=["discovery"])
def discovery_delete(job_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    job = discovery_service.get_job(db, job_id)
    if job.status in ("queued", "running"):
        raise ValidationFailure("stop the job before deleting it")
    db.delete(job)
    db.commit()
    return {"deleted": job_id}


@router.get("/candidates/{candidate_id}", tags=["discovery"])
def candidate_detail(candidate_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return discovery_service.serialize_candidate(discovery_service.get_candidate(db, candidate_id), full=True)


@router.post("/candidates/{candidate_id}/references", tags=["discovery"])
def candidate_reference(candidate_id: str, req: R.ReferenceRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return discovery_service.add_reference(db, candidate_id, req.model_dump())


@router.post("/candidates/{candidate_id}/novelty", tags=["discovery"])
def candidate_novelty(candidate_id: str, req: R.NoveltyRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return discovery_service.update_novelty(db, candidate_id, req.model_dump(exclude_none=True))


# ---------------------------------------------------------------- verification
@router.post("/verification/run", tags=["verification"])
def verification_run(req: R.VerificationRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if req.candidate_id:
        return verification_service.verify_candidate(db, req.candidate_id)
    if req.state_id:
        return verification_service.verify_state(db, req.state_id)
    if req.experiment_id:
        return verification_service.verify_experiment(db, req.experiment_id)
    raise ValidationFailure("provide state_id, candidate_id or experiment_id")


@router.get("/verification/reports", tags=["verification"])
def verification_reports(result: str | None = None, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return verification_service.list_reports(db, result)


@router.get("/verification/queue", tags=["verification"])
def verification_queue(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return verification_service.queue(db)


@router.get("/verification/summary", tags=["verification"])
def verification_summary(db: Session = Depends(get_db)) -> dict[str, Any]:
    runs = db.scalar(select(func.count(func.distinct(VerificationReport.run_id)))) or 0
    return {"checks_by_result": verification_service.counts(db), "runs": int(runs),
            "queue_length": len(verification_service.queue(db))}


# ---------------------------------------------------------------- experiments
@router.post("/experiments/teleportation", tags=["experiments"])
def exp_teleportation(req: R.TeleportationRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = req.model_dump(exclude={"name"}, exclude_none=True)
    return experiment_service.serialize(experiment_service.run(db, "teleportation", cfg, req.name))


@router.post("/experiments/mbqc", tags=["experiments"])
def exp_mbqc(req: R.MBQCRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    if not req.angles and not req.target_unitary:
        raise ValidationFailure("provide measurement angles or a target unitary")
    cfg = req.model_dump(exclude={"name"}, exclude_none=True)
    return experiment_service.serialize(experiment_service.run(db, "mbqc", cfg, req.name))


@router.post("/experiments/transformation", tags=["experiments"])
def exp_transformation(req: R.TransformationRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = req.model_dump(exclude={"name"}, exclude_none=True)
    return experiment_service.serialize(experiment_service.run(db, "transformation", cfg, req.name))


@router.post("/noise/analyze", tags=["noise"])
def noise_analyze(req: R.NoiseRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = req.model_dump(exclude={"name"}, exclude_none=True)
    return experiment_service.serialize(experiment_service.run(db, "noise", cfg, req.name))


@router.post("/benchmarks/run", tags=["benchmarks"])
def benchmarks_run(req: R.BenchmarkRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return experiment_service.serialize(experiment_service.run(db, "benchmark", {"fast": req.fast}, req.name))


@router.get("/experiments", tags=["experiments"])
def experiments(q: str | None = None, type: str | None = None, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return experiment_service.list_experiments(db, q, type)


@router.post("/experiments/compare", tags=["experiments"])
def experiments_compare(req: R.CompareExperimentsRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return to_jsonable(experiment_service.compare(db, req.ids))


@router.get("/experiments/{experiment_id}", tags=["experiments"])
def experiment(experiment_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return experiment_service.serialize(experiment_service.get(db, experiment_id))


@router.delete("/experiments/{experiment_id}", tags=["experiments"])
def experiment_delete(experiment_id: str, db: Session = Depends(get_db)) -> dict[str, str]:
    experiment_service.delete(db, experiment_id)
    return {"deleted": experiment_id}


@router.post("/experiments/{experiment_id}/duplicate", tags=["experiments"])
def experiment_duplicate(experiment_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    return experiment_service.serialize(experiment_service.duplicate(db, experiment_id))


@router.post("/experiments/{experiment_id}/export", tags=["experiments"])
def experiment_export(experiment_id: str, format: str = "json", db: Session = Depends(get_db)) -> Response:
    if format not in ("json", "csv", "markdown"):
        raise ValidationFailure("format must be json, csv or markdown")
    body, mime = experiment_service.export(db, experiment_id, format)
    ext = {"json": "json", "csv": "csv", "markdown": "md"}[format]
    return Response(body, media_type=mime, headers={"Content-Disposition": f'attachment; filename="experiment_{experiment_id}.{ext}"'})


# ---------------------------------------------------------------- settings
@router.get("/settings", tags=["settings"])
def get_settings_api() -> dict[str, Any]:
    return {"settings": settings_service.effective_settings(), "editable": list(settings_service.EDITABLE)}


@router.put("/settings", tags=["settings"])
def put_settings(req: R.SettingsUpdate) -> dict[str, Any]:
    return {"settings": settings_service.update(req.model_dump()), "editable": list(settings_service.EDITABLE)}
