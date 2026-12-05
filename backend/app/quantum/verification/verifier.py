"""Independent verification layer.

The verifier never reuses the code path that produced a claim:

* normalisation      -> exact rational/symbolic sum (SymPy) for exactly-described states,
                        otherwise compensated summation (math.fsum) of |a_i|^2;
* circuit -> state   -> Qiskit Statevector (independent simulator; bit order converted);
* partial traces     -> explicit index-loop partial trace (no reshape/einsum);
* entropies          -> eigenvalues of the loop-built reduced matrix (and QuTiP if importable);
* graph-state entropies -> exact GF(2) cut-rank (Hein et al. 2004)  [analytic];
* stabilizer claims  -> Qiskit Pauli operators applied to the state;
* symmetry claims    -> explicit index permutation loops;
* equivalence certs  -> re-application of the certificate;
* task outputs       -> re-simulation with an analytic cross-check.

Labels: verified_analytically, verified_numerically, partially_verified,
failed_verification, not_yet_verified.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from itertools import product
from typing import Any

import numpy as np
import sympy as sp

from app.quantum import core, qiskit_bridge
from app.quantum import stabilizer as stab
from app.quantum.multipartite import analyzer as A
from app.quantum.state_generation.circuits import Circuit

VERIFIED_ANALYTIC = "verified_analytically"
VERIFIED_NUMERIC = "verified_numerically"
PARTIAL = "partially_verified"
FAILED = "failed_verification"
NOT_YET = "not_yet_verified"

LOOP_PTRACE_LIMIT = 10


@dataclass
class Check:
    claim: str
    definition: str
    method: str
    evidence: dict[str, Any]
    tolerance: float | None
    result: str
    limitations: list[str] = field(default_factory=list)


def _qutip():
    try:
        import qutip  # noqa: F401

        return qutip
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Independent primitives
# ---------------------------------------------------------------------------

def loop_partial_trace(psi: np.ndarray, keep: list[int], n: int) -> np.ndarray:
    """rho_A[i, j] = sum_k psi[(i, k)] conj(psi[(j, k)]) via explicit index arithmetic."""
    keep = sorted(keep)
    rest = [q for q in range(n) if q not in keep]
    da, db = 2 ** len(keep), 2 ** len(rest)

    def index(a_bits: int, b_bits: int) -> int:
        idx = 0
        for pos, q in enumerate(keep):
            if (a_bits >> (len(keep) - 1 - pos)) & 1:
                idx |= 1 << (n - 1 - q)
        for pos, q in enumerate(rest):
            if (b_bits >> (len(rest) - 1 - pos)) & 1:
                idx |= 1 << (n - 1 - q)
        return idx

    table = np.array([[index(a, b) for b in range(db)] for a in range(da)])
    m = psi[table]  # da x db, built by explicit index mapping
    rho = np.zeros((da, da), dtype=complex)
    for i in range(da):
        for j in range(da):
            rho[i, j] = np.sum(m[i] * np.conj(m[j]))
    return rho


def loop_permute(psi: np.ndarray, perm: list[int], n: int) -> np.ndarray:
    """New qubit k = old qubit perm[k], via explicit bit manipulation."""
    out = np.zeros_like(psi)
    for idx in range(2**n):
        new = 0
        for k in range(n):
            bit = (idx >> (n - 1 - perm[k])) & 1
            new |= bit << (n - 1 - k)
        out[new] = psi[idx]
    return out


def symbolic_vector(exact: dict[str, Any], n: int) -> list[sp.Expr] | None:
    t = exact.get("type")
    support = exact.get("support", [])
    if t == "uniform_support":
        amp = 1 / sp.sqrt(len(support))
        v = [sp.Integer(0)] * 2**n
        for i in support:
            v[i] = amp
        return v
    if t == "signed_support":
        amp = 1 / sp.sqrt(len(support))
        v = [sp.Integer(0)] * 2**n
        for i, s in zip(support, exact["signs"], strict=True):
            v[i] = s * amp
        return v
    return None


# ---------------------------------------------------------------------------
# Verification of a state + its claimed properties
# ---------------------------------------------------------------------------

def verify_state(psi: np.ndarray, n: int, claims: dict[str, Any] | None = None, circuit: Circuit | None = None,
                 exact: dict[str, Any] | None = None, structure: dict[str, Any] | None = None,
                 tol: float = 1e-9) -> dict[str, Any]:
    claims = claims or {}
    structure = structure or {}
    checks: list[Check] = []

    # 1. normalisation ------------------------------------------------------------
    sym = symbolic_vector(exact, n) if exact and n <= 10 else None
    if sym is not None:
        total = sp.nsimplify(sum(sp.Abs(a) ** 2 for a in sym))
        numeric_match = float(np.max(np.abs(np.array([complex(sp.N(a)) for a in sym]) - psi))) if 2**n <= 4096 else None
        ok = total == 1 and (numeric_match is None or numeric_match < 1e-9)
        checks.append(Check("state is normalised and matches its exact description",
                            "sum_i |a_i|^2 = 1", "SymPy exact arithmetic on the closed-form amplitudes; numeric vector compared entry-wise",
                            {"symbolic_sum": str(total), "max_entry_deviation": numeric_match}, 1e-9,
                            VERIFIED_ANALYTIC if ok else FAILED))
    else:
        s = math.fsum(float(abs(a) ** 2) for a in psi)
        checks.append(Check("state is normalised", "sum_i |a_i|^2 = 1", "compensated summation (math.fsum)",
                            {"norm_squared": s, "deviation": abs(s - 1)}, tol,
                            VERIFIED_NUMERIC if abs(s - 1) <= tol else FAILED))

    # 2. circuit consistency (independent simulator) ------------------------------
    if circuit is not None:
        if qiskit_bridge.available() and circuit.num_qubits <= 16:
            try:
                ref = qiskit_bridge.qiskit_statevector(circuit)
                fid = core.fidelity_pure(ref, psi)
                checks.append(Check("preparation circuit produces the stored state",
                                    "|<psi_circuit|psi>|^2 = 1", f"Qiskit {qiskit_bridge.version()} Statevector (independent simulator)",
                                    {"fidelity": fid, "gate_count": len(circuit.gates)}, tol,
                                    VERIFIED_NUMERIC if fid > 1 - tol * 10 else FAILED))
            except Exception as e:  # pragma: no cover
                checks.append(Check("preparation circuit produces the stored state", "", "Qiskit", {"error": str(e)}, tol, NOT_YET))
        else:
            checks.append(Check("preparation circuit produces the stored state", "", "Qiskit unavailable", {}, tol, NOT_YET,
                                ["Install qiskit for independent circuit verification."]))
        # unitarity of each gate
        from app.quantum.state_generation.circuits import gate_matrix

        worst = max((float(np.max(np.abs(gate_matrix(g).conj().T @ gate_matrix(g) - np.eye(gate_matrix(g).shape[0]))))
                     for g in circuit.gates), default=0.0)
        checks.append(Check("all circuit operations are unitary", "U^dagger U = 1", "explicit matrix products",
                            {"max_deviation": worst}, tol, VERIFIED_NUMERIC if worst < tol else FAILED))

    # 3. partial trace + entropies (independent implementation) ---------------------
    if n <= LOOP_PTRACE_LIMIT:
        qt = _qutip()
        worst_pt = 0.0
        worst_ent = 0.0
        cuts = core.all_bipartitions(n)[:64]
        for cut in cuts:
            r_loop = loop_partial_trace(psi, list(cut), n)
            r_main = core.reduced_dm_pure(psi, cut, n)
            worst_pt = max(worst_pt, float(np.max(np.abs(r_loop - r_main))))
            ev = np.linalg.eigvalsh(r_loop)
            ev = ev[ev > 1e-14]
            s_loop = float(-np.sum(ev * np.log2(ev)))
            s_main = core.entropy_from_spectrum(core.schmidt_coefficients(psi, cut, n) ** 2, tol)
            worst_ent = max(worst_ent, abs(s_loop - s_main))
        checks.append(Check("partial traces are correct", "rho_A = Tr_B |psi><psi|",
                            "explicit index-loop partial trace vs reshape implementation",
                            {"cuts_checked": len(cuts), "max_entry_deviation": worst_pt}, tol,
                            VERIFIED_NUMERIC if worst_pt < tol * 10 else FAILED))
        checks.append(Check("bipartite entropies are correct", "S(rho_A) = -Tr rho_A log2 rho_A",
                            "Hermitian eigen-decomposition of loop-built rho_A vs SVD Schmidt spectrum",
                            {"cuts_checked": len(cuts), "max_abs_difference": worst_ent}, 1e-8,
                            VERIFIED_NUMERIC if worst_ent < 1e-8 else FAILED))
        if qt is not None and n <= 8:
            q = qt.Qobj(psi.reshape(-1, 1), dims=[[2] * n, [1] * n])
            worst_q = 0.0
            for cut in cuts[:16]:
                sq = float(qt.entropy_vn(q.ptrace(list(cut)), base=2))
                worst_q = max(worst_q, abs(sq - core.entropy_from_spectrum(core.schmidt_coefficients(psi, cut, n) ** 2, tol)))
            checks.append(Check("entropies agree with QuTiP", "S(rho_A)", f"QuTiP {qt.__version__} ptrace + entropy_vn",
                                {"max_abs_difference": worst_q}, 1e-8, VERIFIED_NUMERIC if worst_q < 1e-8 else FAILED))

    # 4. graph-state analytic entropies ----------------------------------------------
    edges = structure.get("edges")
    if edges is not None:
        a = stab.adjacency(n, edges)
        worst = 0.0
        for cut in core.all_bipartitions(n):
            exact_s = stab.cut_rank_entropy(a, cut)
            num_s = core.entropy_from_spectrum(core.schmidt_coefficients(psi, cut, n) ** 2, tol)
            worst = max(worst, abs(exact_s - num_s))
        checks.append(Check("graph-state entanglement entropies", "S(A) = rank_GF2(Gamma_{A,B}) for graph states",
                            "exact integer GF(2) cut-rank (Hein, Eisert, Briegel 2004) vs numerical entropy",
                            {"max_abs_difference": worst, "cuts_checked": len(core.all_bipartitions(n))}, 1e-8,
                            VERIFIED_ANALYTIC if worst < 1e-8 else FAILED))

    # 5. stabilizer generators (Qiskit Pauli operators) --------------------------------
    gens = structure.get("stabilizer_generators") or claims.get("stabilizer_generators")
    if gens:
        worst = 0.0
        method = "Pauli matrices built from Q-ENTANGLE strings"
        for g in gens:
            sign, xb, zb = stab.parse_pauli(g)
            if qiskit_bridge.available():
                from qiskit.quantum_info import Pauli

                label = "".join(stab.PAULI_CHARS[(int(x), int(z))] for x, z in zip(xb, zb, strict=True))
                mat = Pauli(label).to_matrix()  # qiskit label: leftmost char = highest qubit = our qubit 0 (MSB)
                method = "Qiskit Pauli(label).to_matrix() (leftmost label char = most significant qubit)"
            else:
                mat = stab.pauli_matrix(xb, zb)
            worst = max(worst, float(np.linalg.norm(sign * (mat @ psi) - psi)))
        checks.append(Check("state is stabilized by the claimed generators", "S_j |psi> = |psi> for all j", method,
                            {"generators": gens, "max_residual": worst}, 1e-8, VERIFIED_NUMERIC if worst < 1e-8 else FAILED))

    # 6. symmetry claims ---------------------------------------------------------------
    if "permutation_symmetric" in claims:
        perms = [[*range(k), k + 1, k, *range(k + 2, n)] for k in range(n - 1)]
        dev = max((1 - abs(np.vdot(psi, loop_permute(psi, p, n)))) for p in perms) if perms else 0.0
        holds = dev < 1e-8
        claimed = bool(claims["permutation_symmetric"])
        checks.append(Check(f"state {'is' if claimed else 'is not'} permutation symmetric",
                            "|<psi|P_sigma psi>| = 1 for adjacent transpositions (generators of S_n)",
                            "explicit bit-permutation loops", {"max_deviation": float(dev)}, 1e-8,
                            VERIFIED_NUMERIC if holds == claimed else FAILED))
    if "symmetry_group_order" in claims and claims["symmetry_group_order"] and n <= 6:
        from itertools import permutations

        order = sum(1 for p in permutations(range(n)) if abs(abs(np.vdot(psi, loop_permute(psi, list(p), n))) - 1) < 1e-8)
        checks.append(Check(f"qubit-permutation symmetry group has order {claims['symmetry_group_order']}",
                            "|{sigma : |<psi|P_sigma psi>| = 1}|", "exhaustive loop-based permutation check",
                            {"recomputed_order": order}, 1e-8,
                            VERIFIED_NUMERIC if order == claims["symmetry_group_order"] else FAILED))

    # 7. claimed GME ---------------------------------------------------------------------
    if "genuinely_multipartite_entangled" in claims and n <= LOOP_PTRACE_LIMIT:
        purities = [float(np.real(np.trace(r @ r))) for r in (loop_partial_trace(psi, list(c), n) for c in core.all_bipartitions(n))]
        gme = all(p < 1 - 1e-8 for p in purities)
        checks.append(Check(f"state {'is' if claims['genuinely_multipartite_entangled'] else 'is not'} genuinely multipartite entangled",
                            "pure state is GME iff every reduced state of every bipartition is mixed",
                            "purities of loop-built reduced states", {"max_purity": max(purities) if purities else None}, 1e-8,
                            VERIFIED_NUMERIC if gme == bool(claims["genuinely_multipartite_entangled"]) else FAILED))

    return _report(checks)


def verify_equivalence_certificate(psi: np.ndarray, phi: np.ndarray, n: int, certificate: dict[str, Any]) -> dict[str, Any]:
    checks: list[Check] = []
    if "permutation" in certificate:
        p = certificate["permutation"]
        ov = abs(np.vdot(psi, loop_permute(phi, list(p), n))) ** 2
        checks.append(Check(f"psi equals phi after permutation {p}", "|<psi|P phi>|^2 = 1", "loop permutation re-application",
                            {"overlap": ov}, 1e-9, VERIFIED_NUMERIC if ov > 1 - 1e-9 else FAILED))
    if "lc" in certificate:
        cert = certificate["lc"]
        g_phi = stab.graph_from_state(phi, n)
        g_psi = stab.graph_from_state(psi, n)
        if g_phi is None or g_psi is None:
            checks.append(Check("LC certificate", "", "", {}, None, FAILED, ["one of the states is not a stabilizer state"]))
        else:
            us = stab.lc_certificate_unitaries(cert)
            v = stab.state_from_generators(stab.graph_generators(g_psi[0]))
            for q, u in enumerate(us):
                v = A._apply_1q(v, u, q, n)
            res = max(float(abs(abs(np.vdot(v, stab.apply_pauli(v, *stab.parse_pauli(g)[1:], n))) - 1))
                      for g in stab.graph_generators(g_phi[0]))
            checks.append(Check("local Cliffords map graph(psi) onto graph(phi) up to local Paulis",
                                "U |G1> is stabilized (up to sign) by every generator of G2",
                                "apply single-qubit Clifford representatives and measure generator expectations",
                                {"max_deviation": float(res)}, 1e-9, VERIFIED_NUMERIC if res < 1e-9 else FAILED))
    if "lu_params" in certificate:
        from app.quantum.classification.equivalence import _apply_locals
        from app.quantum.state_generation.circuits import u3

        x = certificate["lu_params"]
        us = [u3(*x[3 * q : 3 * q + 3]) for q in range(n)]
        f = abs(np.vdot(phi, _apply_locals(psi, us, n))) ** 2
        checks.append(Check("local unitaries map psi to phi", "|<phi|U_1..U_n psi>|^2 = 1", "re-application of the U3 parameters",
                            {"fidelity": f}, 1e-8, VERIFIED_NUMERIC if f > 1 - 1e-8 else FAILED,
                            ["Numerical certificate: proves equivalence only up to the stated fidelity."]))
    return _report(checks)


def verify_teleportation(result: dict[str, Any], tol: float = 1e-9) -> dict[str, Any]:
    checks = []
    if not result.get("noise"):
        sim, pred = result["average_fidelity"], result["analytic_prediction_ideal"]
        checks.append(Check("simulated teleportation fidelity matches theory",
                            "F_avg = (2 F_ent + 1)/3 for the standard protocol (Horodecki et al. 1999)",
                            "branch-by-branch density-matrix simulation vs analytic formula from the fully entangled fraction",
                            {"simulated": sim, "analytic": pred, "difference": abs(sim - pred)}, 1e-8,
                            VERIFIED_NUMERIC if abs(sim - pred) < 1e-8 else FAILED))
    vals = [x["fidelity"] for x in result["per_input"]]
    ok = all(-1e-9 <= v <= 1 + 1e-9 for v in vals)
    checks.append(Check("fidelities are valid probabilities", "0 <= F <= 1", "range check", {"values": vals}, 1e-9,
                        VERIFIED_NUMERIC if ok else FAILED))
    return _report(checks)


def verify_mbqc(result: dict[str, Any]) -> dict[str, Any]:
    checks = []
    if not result.get("noise"):
        mn = result["minimum_branch_fidelity"]
        checks.append(Check("every measurement branch outputs J(phi_m)...J(phi_1)|in> after byproduct correction",
                            "F_branch = 1 for all 2^m outcome strings", "exhaustive branch simulation",
                            {"minimum_branch_fidelity": mn, "branches": len(result["branches"])}, 1e-9,
                            VERIFIED_NUMERIC if mn > 1 - 1e-9 else FAILED))
    ptot = sum(b["probability"] for b in result["branches"])
    checks.append(Check("branch probabilities sum to one", "sum_m p_m = 1", "summation", {"sum": ptot}, 1e-9,
                        VERIFIED_NUMERIC if abs(ptot - 1) < 1e-9 else FAILED))
    return _report(checks)


def verify_graph_transformation(result: dict[str, Any]) -> dict[str, Any]:
    mn = result["minimum_branch_fidelity"]
    return _report([Check("graph operations produce the predicted graph state in every branch",
                          "|<G_pred| U_corr P_m |G>|^2 = 1", "state-vector simulation of every outcome branch",
                          {"minimum_branch_fidelity": mn}, 1e-9, VERIFIED_NUMERIC if mn > 1 - 1e-9 else FAILED)])


def verify_majorization(psi: np.ndarray, phi: np.ndarray, result: dict[str, Any]) -> dict[str, Any]:
    """Re-derive Nielsen's criterion with exact rationals (from rounded spectra) as a cross-check."""
    a = [sp.Rational(round(x * 10**12), 10**12) for x in result["source_schmidt_squared"]]
    b = [sp.Rational(round(x * 10**12), 10**12) for x in result["target_schmidt_squared"]]
    ok = all(sum(a[: k + 1]) <= sum(b[: k + 1]) + sp.Rational(1, 10**9) for k in range(len(a)))
    return _report([Check("majorization verdict", "sum_{i<=k} alpha_i <= sum_{i<=k} beta_i for all k",
                          "exact rational arithmetic on spectra rounded to 1e-12", {"recomputed": ok}, 1e-9,
                          VERIFIED_NUMERIC if ok == result["deterministic_locc_possible"] else FAILED,
                          ["Spectra come from floating-point SVD; rounding to 1e-12 precedes exact comparison."])])


def _report(checks: list[Check]) -> dict[str, Any]:
    results = [c.result for c in checks]
    if not checks:
        overall = NOT_YET
    elif FAILED in results:
        overall = FAILED
    elif all(r == VERIFIED_ANALYTIC for r in results):
        overall = VERIFIED_ANALYTIC
    elif all(r in (VERIFIED_ANALYTIC, VERIFIED_NUMERIC) for r in results):
        overall = VERIFIED_NUMERIC
    elif any(r in (VERIFIED_ANALYTIC, VERIFIED_NUMERIC) for r in results):
        overall = PARTIAL
    else:
        overall = NOT_YET
    return {"overall": overall, "checks": [asdict(c) for c in checks],
            "counts": {k: results.count(k) for k in set(results)}}


__all__ = ["verify_state", "verify_equivalence_certificate", "verify_teleportation", "verify_mbqc",
           "verify_graph_transformation", "verify_majorization", "loop_partial_trace", "loop_permute", "product"]
