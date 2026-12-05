"""Unified entanglement-analysis service (computes, documents and persists metrics)."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from app.core import resources
from app.core.errors import ValidationFailure
from app.core.serialize import to_jsonable
from app.models.entities import EntanglementAnalysis
from app.quantum import core
from app.quantum import tensor_network as TN
from app.quantum.classification.equivalence import classify_against_catalogue, compare_states
from app.quantum.entanglement import measures as M
from app.quantum.multipartite import analyzer as A
from app.quantum.state_generation.circuits import Circuit
from app.services import state_service

ALL_METRICS = ["von_neumann_entropy", "purity", "linear_entropy", "schmidt_decomposition", "negativity",
               "reduced_density_matrix", "concurrence", "mutual_information", "quantum_fisher_information"]


def analyze(db: Session, state_id: str, subsystem: list[int] | None, metrics: list[str] | None,
            subsystem_b: list[int] | None = None, persist: bool = True) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    n = st.qubit_count
    tol = resources.tolerance()
    sub = sorted(set(subsystem)) if subsystem else list(range(max(1, n // 2)))
    if any(q < 0 or q >= n for q in sub) or (len(sub) >= n and n > 1):
        raise ValidationFailure("subsystem must be a proper, non-empty subset of the qubits", n=n, subsystem=sub)
    metrics = metrics or ["von_neumann_entropy", "purity", "linear_entropy", "schmidt_decomposition", "negativity",
                          "reduced_density_matrix"] + (["concurrence"] if n == 2 else [])
    t0 = time.time()
    results: dict[str, Any] = {}
    for m in metrics:
        if m == "von_neumann_entropy":
            r = M.entropy_metric(psi, sub, tol)
        elif m == "purity":
            r = M.purity_metric(psi, sub, tol)
        elif m == "linear_entropy":
            r = M.linear_entropy_metric(psi, sub, tol)
        elif m == "schmidt_decomposition":
            r = M.schmidt_metric(psi, sub, tol)
        elif m == "negativity":
            r = M.negativity_metric(psi, sub, tol)
        elif m == "reduced_density_matrix":
            if len(sub) > 8:
                raise ValidationFailure("reduced density matrix display limited to 8 qubits")
            r = M.reduced_density_matrix(psi, sub, tol)
        elif m == "concurrence":
            r = M.concurrence_metric(psi, tol)
        elif m == "mutual_information":
            b = sorted(set(subsystem_b or [q for q in range(n) if q not in sub]))
            r = M.mutual_information_metric(psi, sub, b, tol)
        elif m == "quantum_fisher_information":
            r = M.qfi_metric(psi, tol)
        else:
            raise ValidationFailure(f"unknown metric '{m}'", supported=ALL_METRICS)
        d = r.as_dict()
        results[m] = d
        if persist:
            db.add(EntanglementAnalysis(state_id=st.id, metric_name=m, subsystem_partition=d.get("subsystem"),
                                        result=to_jsonable({"value": d["value"], "extra": d.get("extra")}),
                                        numerical_tolerance=tol, method=d["method"]))
    if persist:
        db.commit()
    return {"state_id": st.id, "num_qubits": n, "subsystem": sub, "tolerance": tol, "runtime_seconds": time.time() - t0,
            "metrics": to_jsonable(results)}


def signature(db: Session, state_id: str, include_geometric: bool = True) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    tol = resources.tolerance()
    sig = A.entanglement_signature(psi, st.qubit_count, tol,
                                   circuit_metrics=Circuit.from_dict(st.circuit).metrics() if st.circuit else None,
                                   include_geometric=include_geometric and st.qubit_count <= 10)
    db.add(EntanglementAnalysis(state_id=st.id, metric_name="entanglement_signature", subsystem_partition=None,
                                result=to_jsonable({"k_uniformity": sig["k_uniformity"],
                                                    "gme": sig["genuinely_multipartite_entangled"]}),
                                numerical_tolerance=tol, method="multipartite analyzer"))
    db.commit()
    return to_jsonable({"state_id": st.id, "signature": sig, "notes": [
        "The signature is a screening feature set. Different signatures prove LU-inequivalence for the same labelling; "
        "identical signatures do NOT prove equivalence."]})


def bipartitions(db: Session, state_id: str) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    n = st.qubit_count
    tol = resources.tolerance()
    prof = A.bipartition_profile(psi, n, tol)
    pairwise = A.pairwise_analysis(psi, n, tol) if n <= A.PAIRWISE_LIMIT else None
    return to_jsonable({"state_id": st.id, "num_qubits": n, "tolerance": tol, "bipartitions": prof,
                        "pairwise": pairwise,
                        "heatmap_note": "pairwise matrices: concurrence and mutual information of 2-qubit marginals"})


def equivalence(db: Session, state_a: str, state_b: str, allow_permutations: bool = True, lu_optimization: bool = True) -> dict[str, Any]:
    sa, pa = state_service.load(db, state_a)
    sb, pb = state_service.load(db, state_b)
    resources.check_statevector(max(sa.qubit_count, sb.qubit_count))
    res = compare_states(pa, pb, tol=resources.tolerance(), allow_permutations=allow_permutations,
                         run_lu_optimization=lu_optimization)
    return to_jsonable({"state_a": state_service.serialize(sa), "state_b": state_service.serialize(sb), **res})


def classify(db: Session, state_id: str) -> dict[str, Any]:
    st, psi = state_service.load(db, state_id)
    if st.qubit_count > 8:
        raise ValidationFailure("catalogue classification limited to 8 qubits")
    res = classify_against_catalogue(psi, tol=resources.tolerance())
    return to_jsonable({"state": state_service.serialize(st), **res})


def tensor_network(circuit: dict[str, Any], max_bond: int, cutoff: float) -> dict[str, Any]:
    c = Circuit.from_dict(circuit, max_gates=5000)
    res = TN.simulate_mps(c, max_bond=max_bond, cutoff=cutoff)
    mps = res.pop("_mps")
    if c.num_qubits <= 12:
        from app.quantum.state_generation.circuits import simulate

        dense = simulate(c)
        res["dense_cross_check_fidelity"] = core.fidelity_pure(dense, mps.to_dense())
    res["quimb_available"] = TN.quimb_available()
    res["circuit_metrics"] = c.metrics()
    return to_jsonable(res)
