"""Experiment 3: entanglement transformations.

Implemented (each with exact criteria and explicit simulation where applicable):

1. Bipartite pure-state LOCC conversion across a chosen cut of multipartite states:
   * deterministic: Nielsen's majorization theorem (PRL 83, 436 (1999)),
   * optimal success probability: Vidal's formula (PRL 83, 1046 (1999)),
     P = min_l  sum_{i>=l} alpha_i / sum_{i>=l} beta_i  (coefficients sorted descending).
   These apply to the chosen bipartition only (multipartite LOCC is more restrictive).
2. SLOCC feasibility for 3 qubits (Dur-Vidal-Cirac classes) and the general Schmidt-rank
   obstruction (rank cannot increase under SLOCC).
3. Graph-state transformations by local complementation and Pauli measurements
   (Hein, Eisert, Briegel 2004 rules), simulated with state vectors and checked
   branch-by-branch against the predicted graph state.
4. Circuit preparation of a target state: depth, gate count, ancillas, fidelity.
"""

from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import core
from app.quantum import stabilizer as stab
from app.quantum.classification.equivalence import slocc_class_small
from app.quantum.state_generation import families as F
from app.quantum.state_generation.circuits import Circuit, simulate

S = np.diag([1, 1j]).astype(complex)
Sdg = S.conj().T
Zm = np.diag([1, -1]).astype(complex)
Xm = np.array([[0, 1], [1, 0]], dtype=complex)


# ---------------------------------------------------------------------------
# 1. Majorization / Vidal
# ---------------------------------------------------------------------------

def majorization(psi: np.ndarray, phi: np.ndarray, cut: list[int], tol: float = 1e-10) -> dict[str, Any]:
    n = core.num_qubits_from_dim(psi.size)
    if phi.size != psi.size:
        raise ValidationFailure("source and target must have the same number of qubits")
    a = np.sort(core.schmidt_coefficients(psi, cut, n) ** 2)[::-1]
    b = np.sort(core.schmidt_coefficients(phi, cut, n) ** 2)[::-1]
    m = max(a.size, b.size)
    a, b = np.pad(a, (0, m - a.size)), np.pad(b, (0, m - b.size))
    ca, cb = np.cumsum(a), np.cumsum(b)
    deterministic = bool(np.all(ca <= cb + tol))
    # Vidal: P = min_l E_l(a)/E_l(b), E_l = sum_{i >= l} coefficient
    ta, tb = a[::-1].cumsum()[::-1], b[::-1].cumsum()[::-1]
    ratios = [ta[l] / tb[l] for l in range(m) if tb[l] > tol]
    p = float(min(1.0, min(ratios))) if ratios else 0.0
    return {
        "cut": cut,
        "source_schmidt_squared": a.tolist(),
        "target_schmidt_squared": b.tolist(),
        "deterministic_locc_possible": deterministic,
        "optimal_success_probability": 1.0 if deterministic else p,
        "criterion": "Nielsen 1999 (lambda_psi majorized by lambda_phi) and Vidal 1999 optimal probability",
        "scope": "Exact for the bipartite split A|B; multipartite LOCC (all parties separated) can only be harder.",
        "classical_communication": "one-way from the party performing the measurement (Lo-Popescu)",
    }


# ---------------------------------------------------------------------------
# 2. SLOCC feasibility
# ---------------------------------------------------------------------------

def slocc_feasibility(psi: np.ndarray, phi: np.ndarray, tol: float = 1e-9) -> dict[str, Any]:
    n = core.num_qubits_from_dim(psi.size)
    obstructions = []
    for cut in core.all_bipartitions(n):
        r1 = core.schmidt_rank(core.schmidt_coefficients(psi, cut, n), tol)
        r2 = core.schmidt_rank(core.schmidt_coefficients(phi, cut, n), tol)
        if r2 > r1:
            obstructions.append({"cut": list(cut), "source_rank": r1, "target_rank": r2})
    out: dict[str, Any] = {"schmidt_rank_obstructions": obstructions}
    c1, c2 = slocc_class_small(psi, n, tol), slocc_class_small(phi, n, tol)
    if obstructions:
        out["verdict"] = "impossible"
        out["reason"] = "Schmidt rank would have to increase across some cut (forbidden under SLOCC)."
    elif n == 3 and c1 and c2:
        order = {"GHZ": 3, "W": 2, "A-BC": 1, "B-AC": 1, "C-AB": 1, "A-B-C": 0}
        out["source_class"], out["target_class"] = c1["class"], c2["class"]
        if c1["class"] == c2["class"]:
            out["verdict"] = "possible (same SLOCC class: invertible SLOCC map exists)"
        elif c1["class"] == "GHZ" and c2["class"] == "W":
            out["verdict"] = "possible only non-invertibly (W lies in the closure of the GHZ class; exact conversion requires a degenerating map)"
            out["note"] = "Dur-Vidal-Cirac: GHZ -> W is not possible with non-zero probability by invertible SLOCC; asymptotic/limit only."
        elif order[c1["class"]] < order[c2["class"]] or (c1["class"] == "W" and c2["class"] == "GHZ"):
            out["verdict"] = "impossible"
            out["reason"] = f"{c1['class']} -> {c2['class']} is forbidden (Dur-Vidal-Cirac hierarchy)."
        else:
            out["verdict"] = "possible (non-invertible SLOCC to a lower class)"
    else:
        out["verdict"] = "undetermined (no rank obstruction; full SLOCC classification not implemented for this n)"
    return out


# ---------------------------------------------------------------------------
# 3. Graph-state operations
# ---------------------------------------------------------------------------

def _apply_1q(psi: np.ndarray, u: np.ndarray, q: int, n: int) -> np.ndarray:
    t = np.moveaxis(psi.reshape((2,) * n), q, 0)
    return np.moveaxis(np.tensordot(u, t, axes=([1], [0])), 0, q).reshape(-1)


def sqrt_pauli(p: np.ndarray, sign: int) -> np.ndarray:
    """sqrt(sign * i * P) for Pauli P: (1 + sign*i*P)/sqrt2 (up to the standard convention)."""
    return (np.eye(2) + sign * 1j * p) / np.sqrt(2)


def _remove_qubit(psi: np.ndarray, q: int, n: int, outcome_state: np.ndarray) -> np.ndarray:
    t = np.moveaxis(psi.reshape((2,) * n), q, 0)
    return np.tensordot(outcome_state.conj(), t, axes=([0], [0])).reshape(-1)


def graph_operation(n: int, edges: list[list[int]], ops: list[dict[str, Any]], tol: float = 1e-9) -> dict[str, Any]:
    """Apply a sequence of graph operations and verify each branch by simulation.

    ops: {"op": "lc", "vertex": v} | {"op": "measure_z" | "measure_y", "vertex": v}.
    Vertices keep their ORIGINAL labels; measured vertices are removed.
    Rules (Hein, Eisert, Briegel 2004):
      * LC at a: |tau_a(G)> = sqrt(-iX_a) prod_{b in N_a} sqrt(iZ_b) |G>
      * Z measurement of a: G - a, correction for outcome 1: prod_{b in N_a} Z_b
      * Y measurement of a: tau_a(G) - a, corrections prod_{b in N_a} sqrt(-+iZ_b)
    """
    a = stab.adjacency(n, edges)
    labels = list(range(n))
    psi = F.graph_state(n, edges).vector
    log = []
    branch_count = 1
    min_fid = 1.0
    plus_y = [np.array([1, 1j]) / np.sqrt(2), np.array([1, -1j]) / np.sqrt(2)]
    zb = [np.array([1, 0], dtype=complex), np.array([0, 1], dtype=complex)]
    classical_bits = 0
    for step in ops:
        if "vertex" not in step or "op" not in step:
            raise ValidationFailure("each graph operation needs 'op' and 'vertex' keys")
        v_label = int(step["vertex"])
        if v_label not in labels:
            raise ValidationFailure(f"vertex {v_label} is not present (already measured?)")
        v = labels.index(v_label)
        m = len(labels)
        nb = [int(b) for b in np.nonzero(a[v])[0]]
        kind = step["op"]
        if kind == "lc":
            psi = _apply_1q(psi, sqrt_pauli(Xm, -1), v, m)
            for b in nb:
                psi = _apply_1q(psi, sqrt_pauli(Zm, +1), b, m)
            a = stab.local_complement(a, v)
            fid = core.fidelity_pure(psi, _graph_vec(a))
            min_fid = min(min_fid, fid)
            log.append({"op": "lc", "vertex": v_label, "fidelity_with_predicted": fid, "deterministic": True})
            continue
        if kind not in ("measure_z", "measure_y"):
            raise ValidationFailure(f"unknown graph operation '{kind}'")
        classical_bits += 1
        new_a = (a if kind == "measure_z" else stab.local_complement(a, v))
        new_a = np.delete(np.delete(new_a, v, 0), v, 1)
        predicted = _graph_vec(new_a)
        rows = []
        kept_state = None
        for s in (0, 1):
            basis = zb if kind == "measure_z" else plus_y
            out = _remove_qubit(psi, v, m, basis[s])
            p = float(np.vdot(out, out).real)
            if p < 1e-14:
                continue
            out = out / np.sqrt(p)
            nb_new = [b - (1 if b > v else 0) for b in nb]
            for b in nb_new:
                if kind == "measure_z":
                    corr = Zm if s == 1 else np.eye(2)
                else:
                    corr = sqrt_pauli(Zm, +1 if s == 0 else -1)
                out = _apply_1q(out, corr, b, m - 1)
            fid = core.fidelity_pure(out, predicted)
            rows.append({"outcome": s, "probability": p, "fidelity_with_predicted": fid})
            min_fid = min(min_fid, fid)
            if kept_state is None:
                kept_state = out
        branch_count *= 2
        a = new_a
        labels.pop(v)
        psi = kept_state if kept_state is not None else predicted
        log.append({"op": kind, "vertex": v_label, "branches": rows,
                    "resulting_edges": [[labels[i], labels[j]] for i, j in stab.edges_from_adjacency(a)]})
    return {
        "initial_edges": edges,
        "final_vertices": labels,
        "final_edges": [[labels[i], labels[j]] for i, j in stab.edges_from_adjacency(a)],
        "steps": log,
        "minimum_branch_fidelity": min_fid,
        "all_branches_verified": min_fid > 1 - tol,
        "success_probability": 1.0,
        "classical_bits": classical_bits,
        "ancillas": 0,
        "notes": ["Pauli measurements on graph states succeed deterministically after outcome-dependent local corrections."],
    }


def _graph_vec(a: np.ndarray) -> np.ndarray:
    m = a.shape[0]
    return F.graph_state(m, stab.edges_from_adjacency(a)).vector if m > 0 else np.array([1.0 + 0j])


# ---------------------------------------------------------------------------
# 4. Preparation-circuit comparison
# ---------------------------------------------------------------------------

def preparation_report(target: np.ndarray, circuit: dict[str, Any] | None, reference_circuit: Circuit | None = None) -> dict[str, Any]:
    n = core.num_qubits_from_dim(target.size)
    out: dict[str, Any] = {"num_qubits": n}
    if circuit is not None:
        c = Circuit.from_dict(circuit)
        if c.num_qubits < n:
            raise ValidationFailure("circuit has fewer qubits than the target")
        psi = simulate(c)
        anc = c.num_qubits - n
        if anc:
            # target on the first n qubits, ancillas must end in |0...0>
            t = psi.reshape(2**n, 2**anc)
            p_success = float(np.sum(np.abs(t[:, 0]) ** 2))
            out_state = t[:, 0] / np.sqrt(p_success) if p_success > 1e-14 else t[:, 0]
        else:
            p_success, out_state = 1.0, psi
        out["candidate"] = {**c.metrics(), "ancillas": anc, "fidelity": core.fidelity_pure(out_state, target),
                            "success_probability_postselected": p_success}
    if reference_circuit is not None:
        out["reference"] = {**reference_circuit.metrics(), "ancillas": 0,
                            "fidelity": core.fidelity_pure(simulate(reference_circuit), target)}
    if "candidate" in out and "reference" in out:
        out["comparison"] = {
            "depth_difference": out["candidate"]["depth"] - out["reference"]["depth"],
            "entangling_gate_difference": out["candidate"]["entangling_gate_count"] - out["reference"]["entangling_gate_count"],
        }
    return out


def run_transformation(kind: str, **kw: Any) -> dict[str, Any]:
    if kind == "majorization":
        return majorization(kw["source"], kw["target"], kw["cut"])
    if kind == "slocc":
        return slocc_feasibility(kw["source"], kw["target"])
    if kind == "graph":
        return graph_operation(kw["n"], kw["edges"], kw["ops"])
    if kind == "preparation":
        return preparation_report(kw["target"], kw.get("circuit"), kw.get("reference_circuit"))
    raise ValidationFailure(f"unknown transformation kind '{kind}'")


__all__ = ["majorization", "slocc_feasibility", "graph_operation", "preparation_report", "run_transformation", "product"]
