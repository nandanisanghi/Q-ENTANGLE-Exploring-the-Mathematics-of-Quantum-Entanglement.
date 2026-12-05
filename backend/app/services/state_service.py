"""State registry: generation, persistence, retrieval."""

from __future__ import annotations

from typing import Any

import numpy as np
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import resources
from app.core.errors import NotFound, ValidationFailure
from app.core.serialize import complex_vector, to_jsonable
from app.database import storage
from app.models.entities import QuantumState
from app.quantum import core
from app.quantum.multipartite import analyzer as A
from app.quantum.state_generation import families as F
from app.quantum.state_generation.circuits import Circuit


def summary_signature(psi: np.ndarray, n: int, tol: float) -> dict[str, Any]:
    """Cheap signature subset stored with every state (for listing / dashboards)."""
    prof = A.bipartition_profile(psi, n, tol) if n <= 12 else []
    ents = [p["entropy"] for p in prof]
    gme = bool(prof) and all(e > tol * 10 for e in ents)
    return {
        "mean_entropy": float(np.mean(ents)) if ents else 0.0,
        "max_entropy": float(max(ents)) if ents else 0.0,
        "min_entropy": float(min(ents)) if ents else 0.0,
        "genuinely_multipartite_entangled": gme,
        "bipartitions": len(prof),
    }


def store_generated(db: Session, gs: F.GeneratedState, source: str = "lab", name: str | None = None) -> QuantumState:
    tol = resources.tolerance()
    psi = gs.vector
    if not core.is_normalized(psi, 1e-8):
        raise ValidationFailure("generated state is not normalised", deviation=abs(core.norm_squared(psi) - 1))
    st = QuantumState(
        name=name or gs.name or gs.family, family=gs.family, qubit_count=gs.num_qubits, state_type="pure",
        state_data_reference="", checksum="", generation_method=gs.method,
        generation_parameters=to_jsonable(gs.parameters), random_seed=gs.seed,
        circuit=gs.circuit.as_dict() if gs.circuit is not None else None,
        structure=to_jsonable(gs.structure), exact=to_jsonable(gs.exact) if gs.exact else None, source=source,
        signature_summary=summary_signature(psi, gs.num_qubits, tol),
    )
    db.add(st)
    db.flush()
    st.state_data_reference, st.checksum = storage.save_vector(st.id, psi)
    db.commit()
    return st


def generate(db: Session, family: str, num_qubits: int | None, params: dict[str, Any], seed: int | None,
             name: str | None = None, save: bool = True) -> tuple[F.GeneratedState, QuantumState | None]:
    n_check = num_qubits or 2
    if family == "custom":
        amps = params.get("amplitudes") or []
        n_check = max(1, int(np.log2(max(len(amps), 2))))
    elif family == "circuit":
        n_check = int((params.get("circuit") or {}).get("num_qubits", 1))
    resources.check_statevector(n_check)
    from app.core.config import get_settings

    gs = F.generate(family, num_qubits, params, seed, max_gates=get_settings().max_circuit_gates)
    resources.check_statevector(gs.num_qubits)
    st = store_generated(db, gs, name=name) if save else None
    return gs, st


def get_state(db: Session, state_id: str) -> QuantumState:
    st = db.get(QuantumState, state_id)
    if st is None:
        raise NotFound(f"state '{state_id}' not found")
    return st


def load(db: Session, state_id: str) -> tuple[QuantumState, np.ndarray]:
    st = get_state(db, state_id)
    return st, storage.load_vector(st.state_data_reference, st.checksum)


def rebuild_generated(st: QuantumState, psi: np.ndarray) -> F.GeneratedState:
    return F.GeneratedState(psi, st.family, st.qubit_count, st.generation_parameters or {}, st.generation_method, st.random_seed,
                            Circuit.from_dict(st.circuit) if st.circuit else None, st.structure or {}, st.exact, st.name)


def serialize(st: QuantumState, psi: np.ndarray | None = None, include_vector: bool = False) -> dict[str, Any]:
    d = {
        "id": st.id, "name": st.name, "family": st.family, "qubit_count": st.qubit_count, "state_type": st.state_type,
        "generation_method": st.generation_method, "generation_parameters": st.generation_parameters,
        "random_seed": st.random_seed, "circuit": st.circuit, "structure": st.structure, "source": st.source,
        "signature_summary": st.signature_summary, "created_at": st.created_at.isoformat() if st.created_at else None,
        "checksum": st.checksum,
    }
    if st.circuit:
        d["circuit_metrics"] = Circuit.from_dict(st.circuit).metrics()
    if include_vector and psi is not None:
        d["vector"] = complex_vector(psi)
        d["norm_squared"] = core.norm_squared(psi)
    return d


def list_states(db: Session, q: str | None = None, family: str | None = None, source: str | None = None,
                qubits: int | None = None, limit: int = 100, offset: int = 0) -> dict[str, Any]:
    stmt = select(QuantumState)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(QuantumState.name.ilike(like), QuantumState.family.ilike(like), QuantumState.id.ilike(like)))
    if family:
        stmt = stmt.where(QuantumState.family == family)
    if source:
        stmt = stmt.where(QuantumState.source == source)
    if qubits:
        stmt = stmt.where(QuantumState.qubit_count == qubits)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(QuantumState.created_at.desc()).limit(min(limit, 500)).offset(offset)).all()
    return {"total": total, "items": [serialize(r) for r in rows]}


def delete_state(db: Session, state_id: str) -> None:
    st = get_state(db, state_id)
    storage.delete_vector(st.state_data_reference)
    db.delete(st)
    db.commit()
