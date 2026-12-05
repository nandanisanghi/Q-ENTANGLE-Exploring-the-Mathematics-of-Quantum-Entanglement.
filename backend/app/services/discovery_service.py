"""Discovery job orchestration and candidate repository."""

from __future__ import annotations

import csv
import io
import logging
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import resources
from app.core.errors import Cancelled, NotFound, ValidationFailure
from app.core.serialize import to_jsonable
from app.database.session import SessionLocal
from app.models.entities import DiscoveryCandidate, DiscoveryJob, LiteratureReference
from app.quantum.discovery.engine import CandidateRecord, run_discovery
from app.quantum.discovery.strategies import STRATEGIES
from app.services import state_service
from app.services.settings_service import effective_settings
from app.workers.jobs import manager

log = logging.getLogger("qentangle.discovery")
MAX_DISCOVERY_QUBITS = 8
MAX_BUDGET = 500


def _validate(cfg: dict[str, Any]) -> None:
    n = int(cfg.get("num_qubits", 0))
    if not 2 <= n <= MAX_DISCOVERY_QUBITS:
        raise ValidationFailure(f"discovery supports 2..{MAX_DISCOVERY_QUBITS} qubits")
    resources.check_statevector(n)
    if not cfg.get("strategies"):
        raise ValidationFailure("select at least one strategy", supported=list(STRATEGIES))
    for s in cfg["strategies"]:
        if s not in STRATEGIES:
            raise ValidationFailure(f"unknown strategy '{s}'", supported=list(STRATEGIES))
    if not 1 <= int(cfg.get("budget", 1)) <= MAX_BUDGET:
        raise ValidationFailure(f"budget must be 1..{MAX_BUDGET}")
    if "hypergraph" in cfg["strategies"] and n < 3:
        raise ValidationFailure("hypergraph strategy needs >= 3 qubits")


def start(db: Session, name: str, config: dict[str, Any]) -> DiscoveryJob:
    _validate(config)
    job = DiscoveryJob(name=name or "discovery", configuration=to_jsonable(config), status="queued", progress=0.0)
    db.add(job)
    db.commit()
    timeout = float(effective_settings()["job_timeout_seconds"])
    manager().submit(job.id, lambda stop: _run(job.id, config, stop), timeout)
    return job


def _record_payload(rec: CandidateRecord) -> dict[str, Any]:
    sig = rec.signature or {}
    meta = {
        "provenance": rec.provenance,
        "name": rec.state.name,
        "family": rec.state.family,
        "generation_method": rec.state.method,
        "duplicate_of": rec.duplicate_of,
        "signature": {k: sig.get(k) for k in ("k_uniformity", "is_ame", "genuinely_multipartite_entangled", "product_blocks",
                                               "entropy_by_cut_size", "mps_bond_dimensions", "three_tangle", "n_tangle",
                                               "stabilizer", "geometric_measure", "symmetry", "preparation")} if sig else None,
        "classification": rec.classification,
        "metrics": rec.metrics,
    }
    return to_jsonable(meta)


def _run(job_id: str, config: dict[str, Any], should_stop) -> None:
    db = SessionLocal()
    job = db.get(DiscoveryJob, job_id)
    assert job is not None
    job.status, job.started_at = "running", datetime.now(UTC)
    db.commit()
    row_by_index: dict[int, str] = {}
    last_flush = [0.0]

    def on_candidate(rec: CandidateRecord) -> None:
        # Only accepted candidates are stored as states; rejected ones keep their full provenance (strategy,
        # parameters, seed) in candidate_metadata and can be regenerated exactly, without flooding the registry.
        st = state_service.store_generated(db, rec.state, source="discovery", name=f"{job.name}#{rec.index} {rec.state.name}") if rec.accepted else None
        cls = rec.classification["novelty_status"] if rec.classification else ("rejected" if not rec.accepted else "unclassified")
        row = DiscoveryCandidate(job_id=job_id, state_id=st.id if st else None, index=rec.index, strategy=rec.strategy, accepted=rec.accepted,
                                 rejection_reason=rec.rejection_reason, candidate_metadata=_record_payload(rec),
                                 ranking_metrics=to_jsonable({"scores": rec.scores}), classification_status=cls)
        db.add(row)
        db.commit()
        row_by_index[rec.index] = row.id

    def on_progress(frac: float, msg: str) -> None:
        if time.time() - last_flush[0] > 0.5 or frac >= 1:
            job.progress, job.message = frac, msg
            db.commit()
            last_flush[0] = time.time()

    try:
        out = run_discovery(config, on_candidate, on_progress, should_stop, tol=resources.tolerance())
        for rec in out["records"]:
            rid = row_by_index.get(rec.index)
            if rid and rec.accepted:
                row = db.get(DiscoveryCandidate, rid)
                if row is not None:
                    row.ranking_metrics = to_jsonable({"scores": rec.scores, "weights": out["weights"]})
                    row.weighted_score = rec.weighted_score
        job.status, job.progress = "completed", 1.0
        job.summary = to_jsonable({k: out[k] for k in ("accepted", "rejected", "runtime_seconds", "weights", "score_definitions")})
        job.message = f"completed: {out['accepted']} accepted, {out['rejected']} rejected"
    except Cancelled:
        timed_out = manager().timed_out(job_id)
        job.status = "timeout" if timed_out else "cancelled"
        job.message = "stopped by timeout" if timed_out else "stopped by user"
        job.error_message = job.message
    except Exception as e:  # noqa: BLE001
        log.exception("discovery job %s failed", job_id)
        job.status, job.error_message = "failed", f"{type(e).__name__}: {e}"
    finally:
        job.completed_at = datetime.now(UTC)
        db.commit()
        db.close()


def stop(db: Session, job_id: str) -> DiscoveryJob:
    job = get_job(db, job_id)
    if job.status not in ("queued", "running"):
        raise ValidationFailure(f"job is already {job.status}")
    if not manager().cancel(job_id):
        job.status, job.error_message = "cancelled", "stopped (worker not active)"
        job.completed_at = datetime.now(UTC)
        db.commit()
    return job


def get_job(db: Session, job_id: str) -> DiscoveryJob:
    job = db.get(DiscoveryJob, job_id)
    if job is None:
        raise NotFound(f"discovery job '{job_id}' not found")
    return job


def serialize_job(job: DiscoveryJob, counts: bool = True, db: Session | None = None) -> dict[str, Any]:
    d = {"id": job.id, "name": job.name, "configuration": job.configuration, "status": job.status, "progress": job.progress,
         "message": job.message, "summary": job.summary, "error_message": job.error_message,
         "created_at": job.created_at.isoformat() if job.created_at else None,
         "started_at": job.started_at.isoformat() if job.started_at else None,
         "completed_at": job.completed_at.isoformat() if job.completed_at else None}
    if counts and db is not None:
        rows = db.execute(select(DiscoveryCandidate.accepted).where(DiscoveryCandidate.job_id == job.id)).all()
        d["accepted_count"] = sum(1 for r in rows if r[0])
        d["rejected_count"] = sum(1 for r in rows if not r[0])
    return d


def list_jobs(db: Session) -> list[dict[str, Any]]:
    jobs = db.scalars(select(DiscoveryJob).order_by(DiscoveryJob.created_at.desc()).limit(200)).all()
    return [serialize_job(j, db=db) for j in jobs]


def serialize_candidate(c: DiscoveryCandidate, full: bool = False) -> dict[str, Any]:
    meta = c.candidate_metadata or {}
    d = {"id": c.id, "job_id": c.job_id, "state_id": c.state_id, "index": c.index, "strategy": c.strategy,
         "accepted": c.accepted, "rejection_reason": c.rejection_reason, "weighted_score": c.weighted_score,
         "scores": (c.ranking_metrics or {}).get("scores"), "classification_status": c.classification_status,
         "verification_status": c.verification_status, "name": meta.get("name"), "family": meta.get("family"),
         "verdict": (meta.get("classification") or {}).get("verdict"),
         "k_uniformity": (meta.get("signature") or {}).get("k_uniformity"),
         "novelty_assessment": c.novelty_assessment,
         "created_at": c.created_at.isoformat() if c.created_at else None}
    if full:
        d["metadata"] = meta
        d["ranking_metrics"] = c.ranking_metrics
        d["references"] = [{"id": r.id, "citation": r.citation, "identifier": r.identifier, "notes": r.notes,
                            "reviewer": r.reviewer, "relevance": r.relevance,
                            "created_at": r.created_at.isoformat() if r.created_at else None} for r in c.references]
    return d


def candidates(db: Session, job_id: str, include_rejected: bool = True, sort: str = "score") -> list[dict[str, Any]]:
    get_job(db, job_id)
    stmt = select(DiscoveryCandidate).where(DiscoveryCandidate.job_id == job_id)
    if not include_rejected:
        stmt = stmt.where(DiscoveryCandidate.accepted.is_(True))
    rows = db.scalars(stmt).all()
    out = [serialize_candidate(c) for c in rows]
    if sort == "score":
        out.sort(key=lambda d: (not d["accepted"], -(d["weighted_score"] or 0)))
    else:
        out.sort(key=lambda d: d["index"])
    return out


def get_candidate(db: Session, cid: str) -> DiscoveryCandidate:
    c = db.get(DiscoveryCandidate, cid)
    if c is None:
        raise NotFound(f"candidate '{cid}' not found")
    return c


def rerank(db: Session, job_id: str, weights: dict[str, float]) -> list[dict[str, Any]]:
    """Recompute weighted scores with user weights (component scores are unchanged)."""
    for k, v in weights.items():
        if v < 0:
            raise ValidationFailure(f"weight '{k}' must be >= 0")
    rows = db.scalars(select(DiscoveryCandidate).where(DiscoveryCandidate.job_id == job_id, DiscoveryCandidate.accepted.is_(True))).all()
    for c in rows:
        scores = (c.ranking_metrics or {}).get("scores") or {}
        tot = wsum = 0.0
        for k, w in weights.items():
            s = scores.get(k)
            if s is None or w <= 0:
                continue
            tot += w * s
            wsum += w
        c.weighted_score = tot / wsum if wsum else None
        c.ranking_metrics = {**(c.ranking_metrics or {}), "weights": weights}
    db.commit()
    return candidates(db, job_id, include_rejected=False)


def add_reference(db: Session, cid: str, data: dict[str, Any]) -> dict[str, Any]:
    c = get_candidate(db, cid)
    ref = LiteratureReference(candidate_id=c.id, citation=data["citation"], identifier=data.get("identifier"),
                              notes=data.get("notes"), reviewer=data.get("reviewer"), relevance=data.get("relevance", "related"))
    db.add(ref)
    db.commit()
    return serialize_candidate(c, full=True)


NOVELTY_LEVELS = ["potentially_unexplored_candidate", "under_review", "known_in_literature", "researcher_assessed_novel_candidate"]


def update_novelty(db: Session, cid: str, data: dict[str, Any]) -> dict[str, Any]:
    c = get_candidate(db, cid)
    status = data.get("status")
    if status not in NOVELTY_LEVELS:
        raise ValidationFailure("invalid novelty status", allowed=NOVELTY_LEVELS)
    if status == "researcher_assessed_novel_candidate":
        if not c.references or not data.get("mathematical_assessment"):
            raise ValidationFailure("a novelty assessment requires recorded literature references and a mathematical assessment note")
    c.novelty_assessment = {**(c.novelty_assessment or {}), **data, "updated_at": datetime.now(UTC).isoformat()}
    db.commit()
    return serialize_candidate(c, full=True)


def export(db: Session, job_id: str, fmt: str) -> tuple[str, str]:
    job = get_job(db, job_id)
    rows = candidates(db, job_id)
    if fmt == "json":
        import json

        full = [serialize_candidate(get_candidate(db, r["id"]), full=True) for r in rows]
        return json.dumps(to_jsonable({"job": serialize_job(job, db=db), "candidates": full}), indent=2), "application/json"
    buf = io.StringIO()
    keys = ["index", "id", "strategy", "accepted", "rejection_reason", "weighted_score", "classification_status",
            "verification_status", "k_uniformity", "verdict", "state_id"]
    score_keys = ["validity", "entanglement", "diversity", "preparation", "robustness", "usefulness", "distance_from_known"]
    w = csv.writer(buf)
    w.writerow(keys + [f"score_{k}" for k in score_keys])
    for r in rows:
        sc = r.get("scores") or {}
        w.writerow([r.get(k) for k in keys] + [sc.get(k) for k in score_keys])
    return buf.getvalue(), "text/csv"


def mark_interrupted_jobs() -> None:
    with SessionLocal() as db:
        for j in db.scalars(select(DiscoveryJob).where(DiscoveryJob.status.in_(["queued", "running"]))).all():
            j.status, j.error_message = "interrupted", "server restarted while job was running"
        db.commit()
