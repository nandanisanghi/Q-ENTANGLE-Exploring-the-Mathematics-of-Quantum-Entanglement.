"""State equivalence and classification.

Status vocabulary (never upgraded beyond what the method supports)
-----------------------------------------------------------------
* ``proven_equivalent``     -- an exact discrete certificate (identity, qubit permutation,
  GF(2) local-Clifford solution) was found and verified, or a *complete* invariant
  (2-qubit Schmidt spectrum / 3-qubit SLOCC class) matches.
* ``proven_inequivalent``   -- an invariant of the relation differs by more than
  ``separation_factor * tolerance`` (so the difference cannot be floating-point noise),
  or an exact decision procedure returned "no".
* ``numerically_consistent`` -- a continuous certificate (local unitaries from numerical
  optimisation) reproduces the target to within tolerance. Not a proof.
* ``potentially_equivalent`` -- all computed invariants agree but no certificate was found.
* ``unknown``                -- outside the implemented scope or inconclusive.

All results carry the evidence list: method, kind (exact / numerical / heuristic),
outcome, numbers and tolerances.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from itertools import permutations
from typing import Any

import numpy as np
from scipy.optimize import minimize

from app.quantum import core
from app.quantum import stabilizer as stab
from app.quantum.classification.catalogue import entries_for
from app.quantum.multipartite import analyzer as A
from app.quantum.state_generation.circuits import u3

PROVEN_EQ = "proven_equivalent"
PROVEN_INEQ = "proven_inequivalent"
NUM_CONSISTENT = "numerically_consistent"
POTENTIAL = "potentially_equivalent"
UNKNOWN = "unknown"

PERMUTATION_SEARCH_LIMIT = 7
LU_OPT_LIMIT = 8


@dataclass
class Evidence:
    relation: str
    method: str
    kind: str  # exact | numerical | heuristic
    outcome: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class RelationResult:
    relation: str
    status: str
    summary: str
    evidence: list[Evidence] = field(default_factory=list)


def _r(relation: str, status: str, summary: str, ev: list[Evidence]) -> RelationResult:
    return RelationResult(relation, status, summary, ev)


# ---------------------------------------------------------------------------
# Invariants
# ---------------------------------------------------------------------------

def schmidt_spectra(psi: np.ndarray, n: int, tol: float) -> dict[tuple[int, ...], np.ndarray]:
    out = {}
    for cut in core.all_bipartitions(n):
        lam = core.clean_spectrum(core.schmidt_coefficients(psi, cut, n) ** 2, tol)
        out[cut] = np.sort(lam)[::-1]
    return out


def _spectrum_distance(a: np.ndarray, b: np.ndarray) -> float:
    m = max(a.size, b.size)
    a2 = np.pad(a, (0, m - a.size))
    b2 = np.pad(b, (0, m - b.size))
    return float(np.max(np.abs(a2 - b2)))


def three_qubit_slocc_class(psi: np.ndarray, tol: float) -> str:
    """Dur-Vidal-Cirac classes: A-B-C, A-BC, B-AC, C-AB, W, GHZ (exact criteria)."""
    ranks = [core.schmidt_rank(core.schmidt_coefficients(psi, [q], 3), tol) for q in range(3)]
    if ranks == [1, 1, 1]:
        return "A-B-C"
    if ranks.count(1) == 1:
        q = ranks.index(1)
        others = "".join("ABC"[k] for k in range(3) if k != q)
        return f"{'ABC'[q]}-{others}"
    tau = A.three_tangle(psi)
    return "GHZ" if tau > np.sqrt(tol) else "W"


def slocc_class_small(psi: np.ndarray, n: int, tol: float) -> dict[str, Any] | None:
    if n == 2:
        r = core.schmidt_rank(core.schmidt_coefficients(psi, [0], 2), tol)
        return {"class": "entangled" if r == 2 else "product", "method": "Schmidt rank (complete SLOCC invariant for 2 qubits)"}
    if n == 3:
        return {"class": three_qubit_slocc_class(psi, tol),
                "three_tangle": A.three_tangle(psi),
                "method": "Dur-Vidal-Cirac (2000): local ranks + three-tangle (complete for 3 qubits)"}
    return None


# ---------------------------------------------------------------------------
# Local-unitary optimisation (numerical)
# ---------------------------------------------------------------------------

def _apply_locals(psi: np.ndarray, us: list[np.ndarray], n: int) -> np.ndarray:
    v = psi
    for q, u in enumerate(us):
        v = A._apply_1q(v, u, q, n)
    return v


def lu_optimize(psi: np.ndarray, phi: np.ndarray, n: int, restarts: int = 6, seed: int = 0) -> dict[str, Any]:
    """max_{U_1..U_n} |<phi| U_1 (x) ... (x) U_n |psi>|^2 by L-BFGS-B over U3 angles."""
    rng = np.random.default_rng(seed)

    def unitaries(x: np.ndarray) -> list[np.ndarray]:
        return [u3(*x[3 * q : 3 * q + 3]) for q in range(n)]

    def loss(x: np.ndarray) -> float:
        return 1.0 - abs(np.vdot(phi, _apply_locals(psi, unitaries(x), n))) ** 2

    best: tuple[float, Any] = (np.inf, None)
    for r in range(restarts):
        x0 = np.zeros(3 * n) if r == 0 else rng.uniform(0, 2 * np.pi, 3 * n)
        res = minimize(loss, x0, method="L-BFGS-B", options={"maxiter": 500, "ftol": 1e-15, "gtol": 1e-12})
        if res.fun < best[0]:
            best = (float(res.fun), res.x)
        if best[0] < 1e-12:
            break
    fid = 1 - best[0]
    us = unitaries(best[1])  # type: ignore[arg-type]
    residual = float(np.linalg.norm(_apply_locals(psi, us, n) - phi * np.exp(1j * np.angle(np.vdot(phi, _apply_locals(psi, us, n))))))
    return {"max_fidelity": fid, "residual": residual, "restarts": restarts,
            "unitaries": [[[complex(z).real, complex(z).imag] for z in row] for u in us for row in u],
            "params": [float(v) for v in best[1]]}  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# Main comparison
# ---------------------------------------------------------------------------

def compare_states(psi: np.ndarray, phi: np.ndarray, tol: float = 1e-9, separation_factor: float = 1e3,
                   allow_permutations: bool = True, run_lu_optimization: bool = True, seed: int = 0) -> dict[str, Any]:
    """Compare two pure states. Returns per-relation results and an overall verdict."""
    rel: dict[str, RelationResult] = {}
    if psi.size != phi.size:
        ev = [Evidence("all", "dimension check", "exact", "different Hilbert-space dimension")]
        r = _r("lu", PROVEN_INEQ, "Different number of qubits.", ev)
        return _pack({"lu": r, "lu_up_to_permutation": r, "slocc": r}, None)
    n = core.num_qubits_from_dim(psi.size)
    sep = separation_factor * tol

    # 1. equality up to global phase ------------------------------------------------
    ov = abs(np.vdot(psi, phi)) ** 2
    if ov > 1 - tol:
        ev = [Evidence("equality", "overlap |<psi|phi>|^2", "exact", "identity certificate verified", {"overlap": ov, "tolerance": tol})]
        eq = _r("equality", PROVEN_EQ, "States are equal up to a global phase (identity certificate).", ev)
        return _pack({"equality": eq, "lu": eq, "lu_up_to_permutation": eq, "slocc": eq}, n)
    rel["equality"] = _r("equality", PROVEN_INEQ if ov < 1 - sep else UNKNOWN,
                         f"|<psi|phi>|^2 = {ov:.6g}",
                         [Evidence("equality", "overlap", "exact", "not equal", {"overlap": ov})])

    # 2. LU invariants with fixed labelling -----------------------------------------
    sp1, sp2 = schmidt_spectra(psi, n, tol), schmidt_spectra(phi, n, tol)
    dists = {cut: _spectrum_distance(sp1[cut], sp2[cut]) for cut in sp1}
    worst_cut = max(dists, key=lambda c: dists[c]) if dists else None
    worst = dists[worst_cut] if worst_cut is not None else 0.0
    lu_ev = [Evidence("lu", "Schmidt spectra of all bipartitions (LU invariants)", "exact",
                      "differ" if worst > sep else "agree" if worst <= tol * 100 else "ambiguous",
                      {"max_difference": worst, "worst_cut": list(worst_cut) if worst_cut else None,
                       "separation_threshold": sep})]
    rank1 = {c: int(np.sum(sp1[c] > tol)) for c in sp1}
    rank2 = {c: int(np.sum(sp2[c] > tol)) for c in sp2}
    rank_diff = [list(c) for c in sp1 if rank1[c] != rank2[c]]
    slocc_ev = [Evidence("slocc", "Schmidt ranks of all bipartitions (SLOCC invariants)", "exact",
                         "differ" if rank_diff else "agree", {"cuts_with_different_rank": rank_diff[:10]})]

    # 3. SLOCC ------------------------------------------------------------------------
    c1, c2 = slocc_class_small(psi, n, tol), slocc_class_small(phi, n, tol)
    if rank_diff:
        rel["slocc"] = _r("slocc", PROVEN_INEQ, "Schmidt rank differs across some cut: not SLOCC-convertible.", slocc_ev)
    elif c1 is not None and c2 is not None:
        slocc_ev.append(Evidence("slocc", c1["method"], "exact", f"{c1['class']} vs {c2['class']}", {"a": c1, "b": c2}))
        if c1["class"] == c2["class"]:
            rel["slocc"] = _r("slocc", PROVEN_EQ, f"Both in SLOCC class {c1['class']} (complete classification for n={n}).", slocc_ev)
        else:
            rel["slocc"] = _r("slocc", PROVEN_INEQ, f"SLOCC classes differ: {c1['class']} vs {c2['class']}.", slocc_ev)

    # 4. Stabilizer / LC --------------------------------------------------------------
    lc_result: dict[str, Any] | None = None
    if n <= stab.MAX_PAULI_SPECTRUM_QUBITS:
        g1, g2 = stab.graph_from_state(psi, n), stab.graph_from_state(phi, n)
        if g1 is not None and g2 is not None:
            lc_result = stab.lc_equivalence(g1[0], g2[0])
            kind_outcome = {True: "LC-equivalent", False: "not LC-equivalent", None: "enumeration cap reached"}[lc_result["equivalent"]]
            detail: dict[str, Any] = {"graph_a": stab.edges_from_adjacency(g1[0]), "graph_b": stab.edges_from_adjacency(g2[0]),
                                      "nullspace_dim": lc_result.get("nullspace_dim")}
            if lc_result["equivalent"]:
                detail |= {"certificate": lc_result["certificate"], "permutation": list(range(n))}
            ev = [Evidence("lc", "Van den Nest-Dehaene-De Moor GF(2) system on LC-reduced graphs", "exact",
                           "LC certificate" if lc_result["equivalent"] else kind_outcome, detail)]
            status = {True: PROVEN_EQ, False: PROVEN_INEQ, None: UNKNOWN}[lc_result["equivalent"]]
            rel["lc"] = _r("lc", status, f"Stabilizer states: {kind_outcome} (same qubit labelling).", ev)

    # LU (fixed labelling) ------------------------------------------------------------
    if worst > sep:
        rel["lu"] = _r("lu", PROVEN_INEQ, f"LU invariant (Schmidt spectrum of cut {list(worst_cut or [])}) differs by {worst:.3g}.", lu_ev)
    elif lc_result is not None and lc_result["equivalent"]:
        rel["lu"] = _r("lu", PROVEN_EQ, "Local-Clifford certificate found (LC equivalence implies LU equivalence).",
                       lu_ev + rel["lc"].evidence)
    elif rel.get("slocc") and rel["slocc"].status == PROVEN_INEQ:
        rel["lu"] = _r("lu", PROVEN_INEQ, "SLOCC-inequivalent states cannot be LU-equivalent.", lu_ev + rel["slocc"].evidence)
    elif n == 2 and worst <= tol * 100:
        rel["lu"] = _r("lu", PROVEN_EQ, "Two qubits: equal Schmidt coefficients are a complete LU invariant.", lu_ev)
    elif run_lu_optimization and n <= LU_OPT_LIMIT:
        opt = lu_optimize(psi, phi, n, seed=seed)
        ev = lu_ev + [Evidence("lu", "numerical maximisation of |<phi|U_1..U_n|psi>|^2 (L-BFGS-B, restarts)", "numerical",
                               "certificate found" if opt["max_fidelity"] > 1 - 1e-8 else "no certificate found",
                               {k: opt[k] for k in ("max_fidelity", "residual", "restarts")})]
        if opt["max_fidelity"] > 1 - 1e-8:
            rel["lu"] = _r("lu", NUM_CONSISTENT, f"Local unitaries found with fidelity {opt['max_fidelity']:.12f}.", ev)
            rel["lu"].evidence[-1].detail["certificate_params"] = opt["params"]
        elif lc_result is not None and lc_result["equivalent"] is False:
            rel["lu"] = _r("lu", UNKNOWN, "Not LC-equivalent and optimisation found no LU map; LU<->LC is not guaranteed in general.", ev + rel["lc"].evidence)
        else:
            rel["lu"] = _r("lu", POTENTIAL if worst <= tol * 100 else UNKNOWN,
                           "Invariants agree but the optimiser found no certificate (local optima possible).", ev)
    else:
        rel["lu"] = _r("lu", POTENTIAL if worst <= tol * 100 else UNKNOWN,
                       "Computed invariants agree; no certificate attempted (size limit).", lu_ev)

    # 5. Up to qubit permutations -------------------------------------------------------
    if allow_permutations:
        rel["lu_up_to_permutation"] = _permutation_relation(psi, phi, n, tol, sep, rel, run_lu_optimization, seed)
    return _pack(rel, n)


def _multiset_invariants(sp: dict[tuple[int, ...], np.ndarray], n: int) -> dict[int, list[np.ndarray]]:
    by: dict[int, list[np.ndarray]] = {}
    for cut, s in sp.items():
        by.setdefault(len(cut), []).append(s)
    return {k: sorted(v, key=lambda a: tuple(np.round(a, 8))) for k, v in by.items()}


def _permutation_relation(psi, phi, n, tol, sep, rel, run_lu, seed) -> RelationResult:
    if rel["lu"].status == PROVEN_EQ:
        return _r("lu_up_to_permutation", PROVEN_EQ, "LU-equivalent with identity labelling.", rel["lu"].evidence)
    sp1, sp2 = schmidt_spectra(psi, n, tol), schmidt_spectra(phi, n, tol)
    m1, m2 = _multiset_invariants(sp1, n), _multiset_invariants(sp2, n)
    worst = 0.0
    for k in m1:
        for a, b in zip(m1[k], m2[k], strict=True):
            worst = max(worst, _spectrum_distance(a, b))
    ev = [Evidence("lu_up_to_permutation", "sorted multisets of Schmidt spectra per cut size (permutation-invariant LU invariants)",
                   "exact", "differ" if worst > sep else "agree", {"max_difference": worst})]
    if worst > sep:
        return _r("lu_up_to_permutation", PROVEN_INEQ, "Permutation-invariant LU invariants differ.", ev)
    if n > PERMUTATION_SEARCH_LIMIT:
        return _r("lu_up_to_permutation", POTENTIAL, f"Invariants agree; permutation search skipped for n > {PERMUTATION_SEARCH_LIMIT}.", ev)
    # search permutations whose fixed-label invariants match
    candidates = []
    for perm in permutations(range(n)):
        phi_p = core.permute_qubits(phi, perm, n)
        if abs(abs(np.vdot(psi, phi_p)) - 1) < tol:
            ev.append(Evidence("lu_up_to_permutation", "explicit qubit permutation", "exact", "permutation certificate", {"permutation": list(perm)}))
            return _r("lu_up_to_permutation", PROVEN_EQ, f"Equal after permuting qubits {list(perm)}.", ev)
        sp2p = schmidt_spectra(phi_p, n, tol)
        if max(_spectrum_distance(sp1[c], sp2p[c]) for c in sp1) <= tol * 100:
            candidates.append((perm, phi_p))
    if not candidates:
        ev.append(Evidence("lu_up_to_permutation", "fixed-label invariants for all n! permutations", "exact", "no permutation matches"))
        return _r("lu_up_to_permutation", PROVEN_INEQ, "No qubit permutation makes the labelled LU invariants agree.", ev)
    # stabilizer: exact LC test for each candidate permutation
    g1 = stab.graph_from_state(psi, n) if n <= stab.MAX_PAULI_SPECTRUM_QUBITS else None
    lc_none = False
    if g1 is not None:
        all_stab = True
        for perm, phi_p in candidates:
            g2 = stab.graph_from_state(phi_p, n)
            if g2 is None:
                all_stab = False
                break
            r = stab.lc_equivalence(g1[0], g2[0])
            if r["equivalent"]:
                ev.append(Evidence("lu_up_to_permutation", "GF(2) LC test after permutation", "exact", "LC certificate",
                                   {"permutation": list(perm), "certificate": r["certificate"]}))
                return _r("lu_up_to_permutation", PROVEN_EQ, f"LC-equivalent after permutation {list(perm)} (implies LU).", ev)
            lc_none |= r["equivalent"] is None
        if all_stab and not lc_none:
            ev.append(Evidence("lu_up_to_permutation", "GF(2) LC test for every invariant-compatible permutation", "exact", "none LC-equivalent",
                               {"permutations_tested": len(candidates)}))
    if run_lu and n <= LU_OPT_LIMIT:
        for perm, phi_p in candidates[:6]:
            opt = lu_optimize(psi, phi_p, n, restarts=4, seed=seed)
            if opt["max_fidelity"] > 1 - 1e-8:
                ev.append(Evidence("lu_up_to_permutation", "numerical LU optimisation after permutation", "numerical", "certificate found",
                                   {"permutation": list(perm), "max_fidelity": opt["max_fidelity"]}))
                return _r("lu_up_to_permutation", NUM_CONSISTENT, f"Numerical LU map found after permutation {list(perm)}.", ev)
    return _r("lu_up_to_permutation", POTENTIAL, "Invariants compatible for some permutation, but no certificate found.", ev)


def _pack(rel: dict[str, RelationResult], n: int | None) -> dict[str, Any]:
    overall = rel.get("lu_up_to_permutation") or rel["lu"]
    return {
        "num_qubits": n,
        "relations": {k: {"relation": v.relation, "status": v.status, "summary": v.summary,
                          "evidence": [asdict(e) for e in v.evidence]} for k, v in rel.items()},
        "overall_status": overall.status,
        "overall_relation": overall.relation,
        "limitations": [
            "LU equivalence for general n-qubit states has no complete efficient invariant set; only bounded methods are used.",
            "4+ qubit SLOCC classification (e.g. Verstraete et al. nine families) is not implemented; only Schmidt-rank SLOCC invariants are used for n >= 4.",
            "LC equivalence of stabilizer states implies LU equivalence; the converse (LU<->LC) fails in general.",
            "Numerical LU optimisation can miss certificates (local optima); failure to find one is not a proof of inequivalence.",
        ],
    }


# ---------------------------------------------------------------------------
# Catalogue classification
# ---------------------------------------------------------------------------

APPROX_INVARIANT_WINDOW = 1e-2
APPROX_FIDELITY = 0.999


def _approximate_matches(psi: np.ndarray, n: int, results: list[dict[str, Any]], tol: float, seed: int) -> list[dict[str, Any]]:
    """Heuristic: catalogue states whose permutation-invariant LU invariants are close (but not equal).

    For each, maximise the LU fidelity over invariant-compatible qubit permutations.
    A high fidelity means the candidate is a numerical approximation of a known state,
    which must not be mistaken for a new structure. Heuristic screening only.
    """
    if n > LU_OPT_LIMIT:
        return []
    out = []
    sp1 = _multiset_invariants(schmidt_spectra(psi, n, tol), n)
    for r in results:
        from app.quantum.classification.catalogue import get_entry

        entry = get_entry(r["reference"])
        if entry is None:
            continue
        ref = entry.build(n).vector
        sp2 = _multiset_invariants(schmidt_spectra(ref, n, tol), n)
        diff = max((_spectrum_distance(a, b) for k in sp1 for a, b in zip(sp1[k], sp2[k], strict=True)), default=0.0)
        if diff > APPROX_INVARIANT_WINDOW:
            continue
        perms = list(permutations(range(n))) if n <= PERMUTATION_SEARCH_LIMIT else [tuple(range(n))]
        sp_fixed = schmidt_spectra(psi, n, tol)
        compatible = []
        for perm in perms:
            ref_p = core.permute_qubits(ref, perm, n)
            sp_ref = schmidt_spectra(ref_p, n, tol)
            if max(_spectrum_distance(sp_fixed[c], sp_ref[c]) for c in sp_fixed) <= APPROX_INVARIANT_WINDOW:
                compatible.append(perm)
            if len(compatible) >= 4:
                break
        best = 0.0
        best_perm = None
        for perm in compatible:
            f = lu_optimize(psi, core.permute_qubits(ref, perm, n), n, restarts=3, seed=seed)["max_fidelity"]
            if f > best:
                best, best_perm = f, perm
            if best > 1 - 1e-10:
                break
        if best >= APPROX_FIDELITY:
            out.append({"reference": entry.key, "name": entry.name, "invariant_difference": diff, "max_fidelity": best,
                        "permutation": list(best_perm) if best_perm else None,
                        "kind": "heuristic", "note": "approximate (numerical) match; not an equivalence proof"})
    return sorted(out, key=lambda d: -d["max_fidelity"])

def classify_against_catalogue(psi: np.ndarray, tol: float = 1e-9, deep: bool = True, seed: int = 0) -> dict[str, Any]:
    n = core.num_qubits_from_dim(psi.size)
    sig_vec = None
    results = []
    for entry in entries_for(n):
        ref = entry.build(n).vector
        cmp = compare_states(psi, ref, tol=tol, allow_permutations=True, run_lu_optimization=deep, seed=seed)
        if sig_vec is None:
            sig_vec = A.signature_vector(A.entanglement_signature(psi, n, tol, include_geometric=False))
        ref_vec = A.signature_vector(A.entanglement_signature(ref, n, tol, include_geometric=False))
        results.append({
            "reference": entry.key,
            "name": entry.name,
            "status": cmp["overall_status"],
            "relation": cmp["overall_relation"],
            "summary": cmp["relations"][cmp["overall_relation"]]["summary"],
            "slocc": cmp["relations"].get("slocc", {}).get("status"),
            "signature_distance": float(np.linalg.norm(sig_vec - ref_vec)) if sig_vec.shape == ref_vec.shape else None,
            "comparison": cmp,
        })
    order = {PROVEN_EQ: 0, NUM_CONSISTENT: 1, POTENTIAL: 2, UNKNOWN: 3, PROVEN_INEQ: 4}
    results.sort(key=lambda r: (order[r["status"]], r["signature_distance"] if r["signature_distance"] is not None else 9))
    matches = [r for r in results if r["status"] in (PROVEN_EQ, NUM_CONSISTENT)]
    unresolved = [r for r in results if r["status"] in (POTENTIAL, UNKNOWN)]
    if matches:
        verdict = f"matches known family: {matches[0]['name']} ({matches[0]['status']})"
        novelty = "known"
    elif unresolved:
        verdict = "unresolved: some catalogue comparisons are inconclusive"
        novelty = "unresolved"
    else:
        verdict = "not equivalent (up to LU + permutation) to any catalogue entry for this qubit count"
        novelty = "potentially_unexplored_candidate"
    dists = [r["signature_distance"] for r in results if r["signature_distance"] is not None]
    approximate = _approximate_matches(psi, n, results, tol, seed) if not matches else []
    if approximate and novelty == "potentially_unexplored_candidate":
        verdict += f"; but within fidelity {approximate[0]['max_fidelity']:.8f} of {approximate[0]['name']} (approximate match)"
        novelty = "approximately_known"
    return {
        "approximate_matches": approximate,
        "num_qubits": n,
        "verdict": verdict,
        "novelty_status": novelty,
        "novelty_note": ("'potentially unexplored candidate' only means: inequivalent to the built-in catalogue under the "
                         "implemented tests. It is NOT a novelty claim; a literature and mathematical review is required."),
        "nearest_signature_distance": min(dists) if dists else None,
        "slocc_class": slocc_class_small(psi, n, tol),
        "comparisons": results,
        "catalogue_size_for_n": len(results),
    }
