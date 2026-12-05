"""Multipartite structure analysis and entanglement signatures.

The *entanglement signature* is a screening feature vector. It is built from
local-unitary (LU) invariants (Schmidt spectra of every cut, three-tangle, ...),
so differing signatures prove LU-inequivalence (for the same qubit labelling), but
**identical signatures do not prove equivalence**.
"""

from __future__ import annotations

from itertools import combinations, permutations
from math import factorial
from typing import Any

import numpy as np

from app.quantum import core
from app.quantum import stabilizer as stab
from app.quantum.core import DEFAULT_TOL
from app.quantum.entanglement import measures as M

FULL_PERMUTATION_LIMIT = 7
GEOMETRIC_MEASURE_LIMIT = 12
PAIRWISE_LIMIT = 10


# ---------------------------------------------------------------------------
# Bipartition profile
# ---------------------------------------------------------------------------

def bipartition_profile(psi: np.ndarray, n: int, tol: float = DEFAULT_TOL,
                        cuts: list[tuple[int, ...]] | None = None) -> list[dict[str, Any]]:
    out = []
    for a in cuts or core.all_bipartitions(n):
        s = core.schmidt_coefficients(psi, a, n)
        lam = core.clean_spectrum(s**2, tol)
        ent = core.entropy_from_spectrum(lam, tol)
        out.append({
            "subsystem": list(a),
            "complement": list(core.complement(a, n)),
            "entropy": ent,
            "max_entropy": min(len(a), n - len(a)),
            "schmidt_rank": int(np.sum(lam > tol)),
            "schmidt_spectrum": [float(x) for x in np.sort(lam)[::-1] if x > tol],
            "purity": float(np.sum(lam**2)),
            "linear_entropy": float(1 - np.sum(lam**2)),
            "negativity": M.negativity_pure(np.sqrt(lam)),
            "log_negativity": float(2 * np.log2(max(np.sum(np.sqrt(lam)), 1.0))),
        })
    return out


def three_tangle(psi: np.ndarray) -> float:
    """Coffman-Kundu-Wootters three-tangle tau = 4 |d1 - 2 d2 + 4 d3| (exact polynomial)."""
    a = psi.reshape(2, 2, 2)
    d1 = (a[0, 0, 0] ** 2 * a[1, 1, 1] ** 2 + a[0, 0, 1] ** 2 * a[1, 1, 0] ** 2
          + a[0, 1, 0] ** 2 * a[1, 0, 1] ** 2 + a[1, 0, 0] ** 2 * a[0, 1, 1] ** 2)
    d2 = (a[0, 0, 0] * a[1, 1, 1] * a[0, 1, 1] * a[1, 0, 0] + a[0, 0, 0] * a[1, 1, 1] * a[1, 0, 1] * a[0, 1, 0]
          + a[0, 0, 0] * a[1, 1, 1] * a[1, 1, 0] * a[0, 0, 1] + a[0, 1, 1] * a[1, 0, 0] * a[1, 0, 1] * a[0, 1, 0]
          + a[0, 1, 1] * a[1, 0, 0] * a[1, 1, 0] * a[0, 0, 1] + a[1, 0, 1] * a[0, 1, 0] * a[1, 1, 0] * a[0, 0, 1])
    d3 = (a[0, 0, 0] * a[1, 1, 0] * a[1, 0, 1] * a[0, 1, 1] + a[1, 1, 1] * a[0, 0, 1] * a[0, 1, 0] * a[1, 0, 0])
    return float(4 * abs(d1 - 2 * d2 + 4 * d3))


def sl_invariant_4qubit_H(psi: np.ndarray) -> complex:
    """Lowest-degree 4-qubit SL invariant H = <psi*|sigma_y^{(x)4}|psi> (degree 2)."""
    sy = np.array([[0, -1j], [1j, 0]])
    op = np.kron(np.kron(sy, sy), np.kron(sy, sy))
    return complex(psi @ op @ psi)


def n_tangle(psi: np.ndarray, n: int) -> float | None:
    """|<psi*| sigma_y^{(x)n} |psi>|^2 (Wong & Christensen) -- an SL-invariant for even n."""
    if n % 2:
        return None
    sy = np.array([[0, -1j], [1j, 0]])
    v = psi.copy()
    for q in range(n):
        v = _apply_1q(v, sy, q, n)
    return float(abs(psi @ v) ** 2)


def _apply_1q(psi: np.ndarray, u: np.ndarray, q: int, n: int) -> np.ndarray:
    t = np.moveaxis(psi.reshape((2,) * n), q, 0)
    t = np.tensordot(u, t, axes=([1], [0]))
    return np.moveaxis(t, 0, q).reshape(-1)


# ---------------------------------------------------------------------------
# Symmetry
# ---------------------------------------------------------------------------

def is_invariant(psi: np.ndarray, perm: tuple[int, ...], n: int, tol: float = 1e-8) -> bool:
    """Invariance up to a global phase: |<psi|P psi>| = 1."""
    return abs(abs(np.vdot(psi, core.permute_qubits(psi, perm, n))) - 1) < tol


def symmetry_analysis(psi: np.ndarray, n: int, tol: float = 1e-8) -> dict[str, Any]:
    adjacent = [tuple(list(range(k)) + [k + 1, k] + list(range(k + 2, n))) for k in range(n - 1)]
    fully_symmetric = all(is_invariant(psi, p, n, tol) for p in adjacent) if n > 1 else True
    cyclic = tuple([(k + 1) % n for k in range(n)])
    reflect = tuple(reversed(range(n)))
    out: dict[str, Any] = {
        "permutation_symmetric": fully_symmetric,
        "cyclic_translation_invariant": is_invariant(psi, cyclic, n, tol),
        "reflection_invariant": is_invariant(psi, reflect, n, tol),
        "method": "overlap |<psi|P_sigma psi>| = 1 within tolerance (invariance up to global phase)",
        "tolerance": tol,
    }
    if n <= FULL_PERMUTATION_LIMIT:
        group = [p for p in permutations(range(n)) if is_invariant(psi, p, n, tol)]
        out["symmetry_group_order"] = len(group)
        out["symmetric_group_order"] = factorial(n)
        out["symmetry_group_generators_sample"] = [list(p) for p in group[:12]]
        out["group_method"] = "exhaustive check of all n! qubit permutations"
    else:
        out["symmetry_group_order"] = None
        out["group_method"] = f"exhaustive permutation search skipped for n > {FULL_PERMUTATION_LIMIT}"
    return out


# ---------------------------------------------------------------------------
# Structure
# ---------------------------------------------------------------------------

def product_factorization(psi: np.ndarray, n: int, tol: float = DEFAULT_TOL) -> list[list[int]]:
    """Finest partition of the qubits into blocks with zero entanglement between blocks.

    Exact for pure states up to tolerance: a block A factorises iff S(A) = 0.
    Greedy recursive search over subsets (exponential; n <= 14 by resource limits).
    """
    def split(block: list[int], state: np.ndarray) -> list[list[int]]:
        m = len(block)
        if m == 1:
            return [block]
        for size in range(1, m // 2 + 1):
            for sub in combinations(range(m), size):
                s = core.schmidt_coefficients(state, sub, m)
                if s[0] ** 2 > 1 - tol:  # Schmidt rank 1
                    u, sv, vh = core.schmidt_decomposition(state, sub, m)
                    rest = [k for k in range(m) if k not in sub]
                    left = u[:, 0]
                    right = vh[0]
                    return split([block[k] for k in sub], left) + split([block[k] for k in rest], right)
        return [block]

    return sorted(split(list(range(n)), psi), key=lambda b: b[0])


def geometric_measure(psi: np.ndarray, n: int, restarts: int = 8, iters: int = 200, seed: int = 0,
                      tol: float = 1e-12) -> dict[str, Any]:
    """Geometric measure E_G = 1 - max_{product phi} |<phi|psi>|^2.

    Alternating (higher-order power) maximisation over single-qubit factors with
    random restarts. The maximum found is a LOWER bound on the true maximal overlap,
    so the reported E_G is an UPPER bound on the true geometric measure.
    """
    rng = np.random.default_rng(seed)
    t = psi.reshape((2,) * n)
    best = 0.0
    best_factors: list[np.ndarray] = []
    for r in range(restarts):
        if r == 0:  # deterministic start: dominant computational-basis product
            idx = int(np.argmax(np.abs(psi)))
            factors = [np.eye(2, dtype=complex)[(idx >> (n - 1 - k)) & 1] for k in range(n)]
        else:
            factors = []
            for _ in range(n):
                v = rng.normal(size=2) + 1j * rng.normal(size=2)
                factors.append(v / np.linalg.norm(v))
        prev = -1.0
        for _ in range(iters):
            for k in range(n):
                # c_k = <phi_others|psi>; the optimal k-th factor given the others is c_k/|c_k|
                c = _contract_except(t, factors, k, n)
                nrm = np.linalg.norm(c)
                if nrm < 1e-15:
                    break
                factors[k] = c / nrm
            ov = abs(_overlap(t, factors, n)) ** 2
            if abs(ov - prev) < tol:
                break
            prev = ov
        if prev > best:
            best, best_factors = prev, [f.copy() for f in factors]
    return {
        "value": float(max(0.0, 1 - best)),
        "max_product_overlap": float(best),
        "bound": "upper bound on E_G (local optimisation)",
        "method": f"alternating single-qubit maximisation, {restarts} restarts, <= {iters} sweeps",
        "optimal_product_state": [[complex(x).real for x in f] + [complex(x).imag for x in f] for f in best_factors],
    }


def _contract_except(t: np.ndarray, factors: list[np.ndarray], k: int, n: int) -> np.ndarray:
    letters = "abcdefghijklmnopqrstuvwxyz"
    sub = letters[:n]
    operands: list[Any] = [t]
    spec = [sub]
    for j in range(n):
        if j != k:
            operands.append(factors[j].conj())
            spec.append(sub[j])
    return np.einsum(",".join(spec) + "->" + sub[k], *operands)


def _overlap(t: np.ndarray, factors: list[np.ndarray], n: int) -> complex:
    c = _contract_except(t, factors, 0, n)
    return complex(np.vdot(factors[0], c))


def pairwise_analysis(psi: np.ndarray, n: int, tol: float = DEFAULT_TOL) -> dict[str, Any]:
    conc = np.zeros((n, n))
    mi = np.zeros((n, n))
    single = [M.von_neumann_entropy(core.reduced_dm_pure(psi, [q], n), tol) for q in range(n)]
    for i, j in combinations(range(n), 2):
        r = core.reduced_dm_pure(psi, [i, j], n)
        conc[i, j] = conc[j, i] = M.concurrence(r)
        mi[i, j] = mi[j, i] = single[i] + single[j] - M.von_neumann_entropy(r, tol)
    return {"concurrence": conc.tolist(), "mutual_information": mi.tolist(), "single_qubit_entropy": single}


def mps_bond_dimensions(psi: np.ndarray, n: int, tol: float = DEFAULT_TOL) -> list[int]:
    """Exact MPS bond dimensions = Schmidt ranks across contiguous cuts [0..k] | [k+1..n-1]."""
    return [core.schmidt_rank(core.schmidt_coefficients(psi, list(range(k + 1)), n), tol) for k in range(n - 1)]


# ---------------------------------------------------------------------------
# Signature
# ---------------------------------------------------------------------------

def entanglement_signature(psi: np.ndarray, n: int, tol: float = DEFAULT_TOL, circuit_metrics: dict | None = None,
                           include_geometric: bool = True) -> dict[str, Any]:
    profile = bipartition_profile(psi, n, tol)
    by_size: dict[int, list[float]] = {}
    for p in profile:
        by_size.setdefault(len(p["subsystem"]), []).append(p["entropy"])
    gme = all(p["entropy"] > tol * 10 for p in profile) if n > 1 else False
    k_uniform = 0
    for k in range(1, n // 2 + 1):
        if all(abs(e - k) < 1e-6 for e in by_size.get(k, [])) and by_size.get(k):
            k_uniform = k
        else:
            break
    sig: dict[str, Any] = {
        "qubit_count": n,
        "bipartitions": profile,
        "entropy_by_cut_size": {str(k): {"min": min(v), "max": max(v), "mean": float(np.mean(v))} for k, v in by_size.items()},
        "schmidt_ranks": [p["schmidt_rank"] for p in profile],
        "purity_profile": [p["purity"] for p in profile],
        "negativity_profile": [p["negativity"] for p in profile],
        "genuinely_multipartite_entangled": gme,
        "gme_method": "pure state: GME iff every bipartition has nonzero entropy (exact criterion, evaluated with tolerance)",
        "k_uniformity": k_uniform,
        "is_ame": n > 1 and k_uniform == n // 2,
        "product_blocks": product_factorization(psi, n, tol) if n <= 12 else None,
        "mps_bond_dimensions": mps_bond_dimensions(psi, n, tol),
        "symmetry": symmetry_analysis(psi, n),
        "numerical_precision": {"dtype": "complex128", "tolerance": tol, "norm_deviation": abs(core.norm_squared(psi) - 1)},
    }
    if n == 3:
        sig["three_tangle"] = three_tangle(psi)
    nt = n_tangle(psi, n) if n <= PAIRWISE_LIMIT else None
    if nt is not None:
        sig["n_tangle"] = nt
    if n <= PAIRWISE_LIMIT:
        sig["pairwise"] = pairwise_analysis(psi, n, tol)
    if n <= stab.MAX_PAULI_SPECTRUM_QUBITS:
        gens = stab.stabilizer_generators(psi, n)
        sig["stabilizer"] = {
            "is_stabilizer_state": gens is not None,
            "generators": gens,
            "stabilizer_renyi_entropy_M2": stab.stabilizer_renyi_entropy(psi, n),
            "method": "Pauli spectrum via Walsh-Hadamard transform; stabilizer iff exactly 2^n Paulis have |<P>| = 1",
        }
        if gens is not None:
            X, Z, _ = stab.tableau_from_strings(gens)
            a, ops = stab.tableau_to_graph(X, Z)
            sig["stabilizer"]["lc_equivalent_graph"] = {"edges": stab.edges_from_adjacency(a), "local_ops": ops}
    if include_geometric and n <= GEOMETRIC_MEASURE_LIMIT:
        sig["geometric_measure"] = geometric_measure(psi, n)
    if circuit_metrics:
        sig["preparation"] = circuit_metrics
    return sig


def signature_vector(sig: dict[str, Any]) -> np.ndarray:
    """Permutation-invariant numeric feature vector used for similarity screening.

    Sorted entropies per cut size, normalised by the maximal entropy, plus M2 and E_G.
    """
    n = sig["qubit_count"]
    feats: list[float] = []
    for k in range(1, n // 2 + 1):
        vals = sorted(p["entropy"] / k for p in sig["bipartitions"] if len(p["subsystem"]) == k)
        feats.extend([float(np.mean(vals)), float(np.min(vals)), float(np.max(vals)), float(np.std(vals))])
    feats.append(float(sig.get("stabilizer", {}).get("stabilizer_renyi_entropy_M2", 0.0)) / max(n, 1))
    feats.append(float(sig.get("geometric_measure", {}).get("value", 0.0)))
    return np.array(feats)
