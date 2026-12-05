"""Runs the independent verification layer and persists reports."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailure
from app.core.serialize import to_jsonable
from app.models.entities import DiscoveryCandidate, Experiment, VerificationReport
from app.quantum.multipartite import analyzer as A
from app.quantum.state_generation.circuits import Circuit
from app.quantum.verification import verifier as V
from app.services import discovery_service, state_service


def _persist(db: Session, report: dict[str, Any], candidate_id: str | None = None, state_id: str | None = None,
             experiment_id: str | None = None) -> str:
    run_id = uuid.uuid4().hex
    for c in report["checks"]:
        db.add(VerificationReport(run_id=run_id, candidate_id=candidate_id, state_id=state_id, experiment_id=experiment_id,
                                  claim=c["claim"], definition=c.get("definition", ""), method=c["method"],
                                  evidence=to_jsonable(c["evidence"]), result=c["result"], tolerance=c["tolerance"],
                                  limitations=c.get("limitations", [])))
    db.commit()
    return run_id


def verify_state(db: Session, state_id: str, candidate_id: str | None = None) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    n = st.qubit_count
    claims: dict[str, Any] = {}
    if n <= 10:
        sym = A.symmetry_analysis(psi, n)
        claims["permutation_symmetric"] = sym["permutation_symmetric"]
        if sym.get("symmetry_group_order"):
            claims["symmetry_group_order"] = sym["symmetry_group_order"]
        prof = A.bipartition_profile(psi, n)
        claims["genuinely_multipartite_entangled"] = all(p["entropy"] > 1e-8 for p in prof)
    structure = dict(st.structure or {})
    if candidate_id:
        cand = discovery_service.get_candidate(db, candidate_id)
        sig = (cand.candidate_metadata or {}).get("signature") or {}
        stab_info = sig.get("stabilizer") or {}
        if stab_info.get("generators"):
            structure["stabilizer_generators"] = stab_info["generators"]
        if sig.get("genuinely_multipartite_entangled") is not None:
            claims["genuinely_multipartite_entangled"] = sig["genuinely_multipartite_entangled"]
        if (sig.get("symmetry") or {}).get("permutation_symmetric") is not None:
            claims["permutation_symmetric"] = sig["symmetry"]["permutation_symmetric"]
            if sig["symmetry"].get("symmetry_group_order"):
                claims["symmetry_group_order"] = sig["symmetry"]["symmetry_group_order"]
    report = V.verify_state(psi, n, claims=claims, circuit=Circuit.from_dict(st.circuit) if st.circuit else None,
                            exact=st.exact, structure=structure)
    # equivalence claims of a candidate: re-verify the best catalogue certificate
    if candidate_id:
        cand = discovery_service.get_candidate(db, candidate_id)
        cls = (cand.candidate_metadata or {}).get("classification") or {}
        extra = _verify_classification_claims(psi, n, cls)
        if extra:
            report["checks"] += extra["checks"]
            report = V._report([V.Check(**c) for c in report["checks"]])
    run_id = _persist(db, report, candidate_id=candidate_id, state_id=state_id)
    if candidate_id:
        cand = discovery_service.get_candidate(db, candidate_id)
        cand.verification_status = report["overall"]
        db.commit()
    return to_jsonable({"run_id": run_id, "state_id": state_id, "candidate_id": candidate_id, **report})


def _verify_classification_claims(psi, n, cls: dict[str, Any]) -> dict[str, Any] | None:
    from app.quantum.classification.catalogue import get_entry

    for comp in cls.get("comparisons", []):
        if comp["status"] not in ("proven_equivalent", "numerically_consistent"):
            continue
        entry = get_entry(comp["reference"])
        if entry is None:
            continue
        ref = entry.build(n).vector
        for rel in comp["comparison"]["relations"].values():
            for ev in rel["evidence"]:
                d = ev.get("detail") or {}
                cert: dict[str, Any] = {}
                if "permutation" in d and ev["outcome"] in ("permutation certificate", "LC certificate"):
                    if "certificate" in d:
                        from app.quantum import core

                        ref_p = core.permute_qubits(ref, d["permutation"], n)
                        rep = V.verify_equivalence_certificate(psi, ref_p, n, {"lc": d["certificate"]})
                        _label(rep, comp["name"])
                        return rep
                    cert["permutation"] = d["permutation"]
                if "certificate_params" in d:
                    cert["lu_params"] = d["certificate_params"]
                if cert:
                    rep = V.verify_equivalence_certificate(psi if "permutation" not in cert else psi, ref, n, cert)
                    _label(rep, comp["name"])
                    return rep
    return None


def _label(rep: dict[str, Any], name: str) -> None:
    for c in rep["checks"]:
        c["claim"] = f"[equivalence to {name}] {c['claim']}"


def verify_candidate(db: Session, candidate_id: str) -> dict[str, Any]:
    cand = discovery_service.get_candidate(db, candidate_id)
    if not cand.state_id:
        raise ValidationFailure("candidate has no stored state")
    return verify_state(db, cand.state_id, candidate_id=cand.id)


def verify_experiment(db: Session, experiment_id: str) -> dict[str, Any]:
    exp = db.get(Experiment, experiment_id)
    if exp is None:
        from app.core.errors import NotFound

        raise NotFound(f"experiment '{experiment_id}' not found")
    r = exp.results
    if exp.experiment_type == "teleportation":
        rep = V.verify_teleportation(r)
    elif exp.experiment_type == "mbqc":
        rep = V.verify_mbqc(r)
    elif exp.experiment_type == "transformation" and r.get("kind") == "graph":
        rep = V.verify_graph_transformation(r["result"])
    elif exp.experiment_type == "transformation" and r.get("kind") == "majorization":
        cfg = exp.configuration
        _, a = state_service.load(db, cfg["source_state_id"])
        _, b = state_service.load(db, cfg["target_state_id"])
        rep = V.verify_majorization(a, b, r["result"])
    else:
        rep = {"overall": V.NOT_YET, "checks": [], "counts": {}}
    run_id = _persist(db, rep, experiment_id=experiment_id)
    exp.verification_status = rep["overall"]
    db.commit()
    return to_jsonable({"run_id": run_id, "experiment_id": experiment_id, **rep})


def list_reports(db: Session, result: str | None = None, limit: int = 300) -> list[dict[str, Any]]:
    stmt = select(VerificationReport).order_by(VerificationReport.created_at.desc())
    if result:
        stmt = stmt.where(VerificationReport.result == result)
    return [{"id": r.id, "run_id": r.run_id, "candidate_id": r.candidate_id, "state_id": r.state_id,
             "experiment_id": r.experiment_id, "claim": r.claim, "definition": r.definition, "method": r.method,
             "evidence": r.evidence, "result": r.result, "tolerance": r.tolerance, "limitations": r.limitations,
             "created_at": r.created_at.isoformat() if r.created_at else None}
            for r in db.scalars(stmt.limit(limit)).all()]


def queue(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(DiscoveryCandidate).where(DiscoveryCandidate.accepted.is_(True),
                                                       DiscoveryCandidate.verification_status == "not_yet_verified")
                      .order_by(DiscoveryCandidate.created_at.desc()).limit(200)).all()
    return [discovery_service.serialize_candidate(c) for c in rows]


def counts(db: Session) -> dict[str, int]:
    rows = db.execute(select(VerificationReport.result, func.count()).group_by(VerificationReport.result)).all()
    return {r[0]: int(r[1]) for r in rows}
