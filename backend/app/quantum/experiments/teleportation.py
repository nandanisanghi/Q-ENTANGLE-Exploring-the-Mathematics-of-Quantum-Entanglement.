"""Experiment 1: (assisted) quantum teleportation with a multipartite resource.

Protocol (fully simulated, no shortcut formulas in the main path)
-----------------------------------------------------------------
Resource qubits: sender ``a``, receiver ``b``, the rest are *assistants*.
1. Each assistant measures in a basis X, Y or Z (choice optimised over the ideal resource);
   outcomes m are broadcast (1 classical bit each).
2. Given m, the receiver's pre-agreed correction U_m is the unitary that maps the
   conditional pair state closest to |Phi+> (computed exactly from the fully
   entangled fraction in the magic basis).
3. Sender performs a Bell measurement on (input, a) -> 2 classical bits k.
4. Receiver applies conj(P_k)^{-1} U_m^dagger.
Average fidelity is computed exactly over the six Pauli eigenstates (a state 2-design,
so it equals the Haar average), optionally also estimated from sampled shots.

Independent check: for the standard protocol the average fidelity equals
(2 F + 1) / 3 with F = sum_m p_m <Phi+|(1 (x) U_m^dag) rho_ab|m (1 (x) U_m)|Phi+>
(Horodecki et al. 1999; Bowen & Bose 2001). The verifier compares both numbers.
"""

from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import core
from app.quantum.noise.channels import apply_noise

SQ2 = 1 / np.sqrt(2)
PAULIS = [np.eye(2, dtype=complex), np.array([[0, 1], [1, 0]], dtype=complex),
          np.array([[0, -1j], [1j, 0]], dtype=complex), np.diag([1, -1]).astype(complex)]
PAULI_NAMES = ["I", "X", "Y", "Z"]
PHI_PLUS = np.array([1, 0, 0, 1], dtype=complex) * SQ2
MAGIC = np.array([[1, 0, 0, 1], [1j, 0, 0, -1j], [0, 1j, 1j, 0], [0, 1, -1, 0]], dtype=complex).T * SQ2  # columns e_1..e_4

BASES = {
    "Z": [np.array([1, 0], dtype=complex), np.array([0, 1], dtype=complex)],
    "X": [np.array([1, 1], dtype=complex) * SQ2, np.array([1, -1], dtype=complex) * SQ2],
    "Y": [np.array([1, 1j], dtype=complex) * SQ2, np.array([1, -1j], dtype=complex) * SQ2],
}

SIX_STATES = {
    "|0>": (0.0, 0.0), "|1>": (np.pi, 0.0), "|+>": (np.pi / 2, 0.0),
    "|->": (np.pi / 2, np.pi), "|+i>": (np.pi / 2, np.pi / 2), "|-i>": (np.pi / 2, 3 * np.pi / 2),
}


def bloch_state(theta: float, phi: float) -> np.ndarray:
    return np.array([np.cos(theta / 2), np.exp(1j * phi) * np.sin(theta / 2)], dtype=complex)


def fully_entangled_fraction(rho2: np.ndarray) -> tuple[float, np.ndarray]:
    """F = max_U <Phi+|(1 (x) U^dag) rho (1 (x) U)|Phi+> and the optimal U.

    Maximally entangled states are (up to phase) real combinations of the magic basis,
    so F = lambda_max(Re T), T_ij = <e_i|rho|e_j>; the maximiser |Phi> = sum_i v_i |e_i>
    equals (1 (x) U)|Phi+> with U = sqrt2 * C^T (C = coefficient matrix of |Phi>).
    """
    t = MAGIC.conj().T @ rho2 @ MAGIC
    w, v = np.linalg.eigh(np.real(t))
    phi = MAGIC @ v[:, -1].astype(complex)
    u = np.sqrt(2) * phi.reshape(2, 2).T
    return float(w[-1]), u


def _project_reduce(rho: np.ndarray, n: int, factors: list[tuple[tuple[int, ...], np.ndarray]], keep: list[int]) -> np.ndarray:
    """Unnormalised reduced state on ``keep`` after projecting the other qubits onto product of ``factors``.

    Every qubit not in ``keep`` must be covered by exactly one factor.
    """
    measured = [q for f in factors for q in f[0]]
    if sorted(measured + keep) != list(range(n)):
        raise ValidationFailure("projection factors must cover all non-kept qubits exactly once")
    mu = np.array([1.0 + 0j])
    for _, vec in factors:
        mu = np.kron(mu, vec)
    order = measured + keep
    t = rho.reshape((2,) * (2 * n)).transpose(order + [n + q for q in order])
    dm, dk = 2 ** len(measured), 2 ** len(keep)
    t = t.reshape(dm, dk, dm, dk)
    return np.einsum("a,aibj,b->ij", mu.conj(), t, mu)


def assisted_fully_entangled_fraction(state: np.ndarray, n: int, a: int, b: int, is_density: bool = False,
                                      bases: list[str] | None = None) -> dict[str, Any]:
    """Average fully entangled fraction of pair (a, b) after optimal assistant measurements."""
    if a == b or not (0 <= a < n and 0 <= b < n):
        raise ValidationFailure("sender and receiver must be distinct qubits of the resource")
    rho = state if is_density else core.ket_to_dm(state)
    others = [q for q in range(n) if q not in (a, b)]
    pair = sorted([a, b])
    swap = pair[0] != a  # reduced matrices are ordered (min, max); we want (a, b)
    if bases is not None:
        choices = [tuple(bases)]
    elif 3 ** len(others) <= 243:
        choices = list(product("XYZ", repeat=len(others)))
    else:
        choices = [tuple(c * len(others)) for c in "XYZ"]
    best: dict[str, Any] | None = None
    for ch in choices:
        total = 0.0
        branches = []
        for outcome in product((0, 1), repeat=len(others)):
            factors: list[tuple[tuple[int, ...], np.ndarray]] = [((q,), BASES[ch[i]][outcome[i]]) for i, q in enumerate(others)]
            r = _project_reduce(rho, n, factors, pair) if others else core.reduced_dm(rho, pair, n)
            p = float(np.real(np.trace(r)))
            if p < 1e-14:
                continue
            r = r / p
            if swap:
                r = r.reshape(2, 2, 2, 2).transpose(1, 0, 3, 2).reshape(4, 4)
            f, u = fully_entangled_fraction(r)
            total += p * f
            branches.append({"outcome": "".join(map(str, outcome)), "probability": p, "fef": f, "correction": u})
        if best is None or total > best["average_fef"] + 1e-12:
            best = {"bases": list(ch), "average_fef": total, "branches": branches}
    assert best is not None
    best["average_teleportation_fidelity"] = (2 * best["average_fef"] + 1) / 3
    best["assistants"] = others
    return best


def simulate_teleportation(resource: np.ndarray, n: int, sender: int, receiver: int, inputs: dict[str, tuple[float, float]] | None = None,
                           noise: dict[str, Any] | None = None, shots: int = 0, seed: int | None = None,
                           bases: list[str] | None = None) -> dict[str, Any]:
    ideal = assisted_fully_entangled_fraction(resource, n, sender, receiver, bases=bases)
    others = ideal["assistants"]
    bases_used: list[str] = ideal["bases"]
    rho_res = core.ket_to_dm(resource)
    if noise and noise.get("channel") and float(noise.get("p", 0)) > 0:
        rho_res = apply_noise(rho_res, noise["channel"], float(noise["p"]), noise.get("qubits"), n)
    inputs = inputs or SIX_STATES
    N = n + 1
    s, r = sender + 1, receiver + 1
    corrections = {br["outcome"]: br["correction"] for br in ideal["branches"]}
    bell_states = [np.kron(np.eye(2), P) @ PHI_PLUS for P in PAULIS]  # (1 (x) P_k)|Phi+>
    per_input: list[dict[str, Any]] = []
    rng = np.random.default_rng(seed)
    shot_fids: list[float] = []
    for label, (th, ph) in inputs.items():
        psi_in = bloch_state(th, ph)
        rho = np.kron(core.ket_to_dm(psi_in), rho_res)
        fid = 0.0
        branch_rows = []
        for k, bell in enumerate(bell_states):
            for outcome in product((0, 1), repeat=len(others)):
                key = "".join(map(str, outcome))
                factors: list[tuple[tuple[int, ...], np.ndarray]] = [((0, s), bell)] + [((q + 1,), BASES[bases_used[i]][outcome[i]]) for i, q in enumerate(others)]
                out = _project_reduce(rho, N, factors, [r])
                p = float(np.real(np.trace(out)))
                if p < 1e-14:
                    continue
                u = corrections.get(key, np.eye(2))
                c = np.linalg.inv(PAULIS[k].conj()) @ u.conj().T
                final = c @ (out / p) @ c.conj().T
                f = float(np.real(psi_in.conj() @ final @ psi_in))
                fid += p * f
                branch_rows.append({"bell": PAULI_NAMES[k], "assist": key, "p": p, "fidelity": f})
        per_input.append({"input": label, "fidelity": fid, "branches": branch_rows})
        if shots > 0:
            probs = np.array([b["p"] for b in branch_rows])
            idx = rng.choice(len(branch_rows), size=shots, p=probs / probs.sum())
            # each shot: a projective check of the output against the input state succeeds w.p. f
            succ = rng.random(shots) < np.array([branch_rows[i]["fidelity"] for i in idx])
            shot_fids.append(float(np.mean(succ)))
    avg = float(np.mean([x["fidelity"] for x in per_input]))
    result: dict[str, Any] = {
        "sender": sender, "receiver": receiver, "assistants": others, "assistant_bases": bases_used,
        "average_fidelity": avg,
        "per_input": [{"input": x["input"], "fidelity": x["fidelity"]} for x in per_input],
        "analytic_prediction_ideal": ideal["average_teleportation_fidelity"],
        "average_fully_entangled_fraction_ideal": ideal["average_fef"],
        "classical_limit": 2 / 3,
        "bell_baseline": 1.0,
        "beats_classical_limit": avg > 2 / 3 + 1e-9,
        "resources": {
            "resource_qubits": n, "bell_measurements": 1, "assistant_measurements": len(others),
            "classical_bits": 2 + len(others), "two_qubit_gates_for_bell_measurement": 1,
        },
        "noise": noise or None,
        "branch_detail_example": per_input[0]["branches"][:16] if per_input else [],
        "notes": [
            "Average over the six Pauli eigenstates (a 2-design) equals the Haar-average fidelity.",
            "Receiver corrections are calibrated on the ideal resource; under noise they are not re-optimised.",
            "Classical limit 2/3 is the best average fidelity achievable without entanglement (measure-and-prepare).",
        ],
    }
    if shots > 0:
        m = float(np.mean(shot_fids))
        result["shot_estimate"] = {"shots_per_input": shots, "mean": m,
                                   "standard_error": float(np.sqrt(max(m * (1 - m), 1e-12) / (shots * len(shot_fids)))),
                                   "seed": seed}
    return result
