"""Experiment 2: measurement-based quantum computation on a 1D cluster state.

Scope (deliberately bounded)
----------------------------
A linear cluster of m+1 qubits processes ONE logical qubit: measuring qubit j in the
XY-plane basis {(|0> +- e^{i alpha}|1>)/sqrt2} teleports the logical state to qubit j+1
and applies J(phi) = H P(-phi) (P = diag(1, e^{i theta})), with the Pauli byproduct
X^s. Feed-forward adapts alpha = (-1)^x phi. Derivation:
    CZ (a|0> + b|1>)|+>  --<+-_alpha| on qubit j-->  X^s H P(-alpha) (a|0> + b|1>).
Byproducts propagate as X^x Z^z -> (after J) X^{s xor z} Z^x and are removed at the end.

1D clusters implement arbitrary single-qubit unitaries (via Euler-type products of J);
they are NOT universal. Universal MBQC needs 2D cluster states (Raussendorf & Briegel
2001), which are not simulated here as computational patterns.

Every outcome branch is simulated explicitly with a state vector (no sampling), so
the reported output fidelity is exact for every branch.
"""

from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import core
from app.quantum.noise.channels import apply_noise
from app.quantum.state_generation.circuits import apply_mcz, apply_unitary

H = np.array([[1, 1], [1, -1]], dtype=complex) / np.sqrt(2)
Xm = np.array([[0, 1], [1, 0]], dtype=complex)
Zm = np.diag([1, -1]).astype(complex)
MAX_MEASUREMENTS = 10


def J(phi: float) -> np.ndarray:
    return H @ np.diag([1, np.exp(-1j * phi)])


def xy_basis(alpha: float) -> list[np.ndarray]:
    return [np.array([1, np.exp(1j * alpha)]) / np.sqrt(2), np.array([1, -np.exp(1j * alpha)]) / np.sqrt(2)]


def run_1d_pattern(angles: list[float], input_state: np.ndarray | None = None, noise: dict[str, Any] | None = None) -> dict[str, Any]:
    m = len(angles)
    if m < 1 or m > MAX_MEASUREMENTS:
        raise ValidationFailure(f"number of measurement angles must be 1..{MAX_MEASUREMENTS}")
    n = m + 1
    psi_in = np.array([1, 1], dtype=complex) / np.sqrt(2) if input_state is None else np.asarray(input_state, dtype=complex)
    psi_in = psi_in / np.linalg.norm(psi_in)
    # preparation: input on qubit 0, |+> elsewhere, CZ chain
    plus = np.array([1, 1], dtype=complex) / np.sqrt(2)
    state = psi_in
    for _ in range(m):
        state = np.kron(state, plus)
    for k in range(m):
        state = apply_mcz(state, [k, k + 1], n)
    target = psi_in.copy()
    for phi in angles:
        target = J(phi) @ target
    noisy = bool(noise and noise.get("channel") and float(noise.get("p", 0)) > 0)
    rho0: Any = apply_noise(core.ket_to_dm(state), noise["channel"], float(noise["p"]), None, n) if noisy else None  # type: ignore[index]

    branches: list[dict[str, Any]] = []
    total_fid = 0.0
    for outcomes in product((0, 1), repeat=m):
        x = z = 0
        vec_or_rho: Any = rho0 if noisy else state
        adapted = []
        for j, (phi, s) in enumerate(zip(angles, outcomes, strict=True)):
            alpha = phi if x == 0 else -phi
            adapted.append(alpha)
            b = xy_basis(alpha)[s]
            proj = np.outer(b, b.conj())
            if noisy:
                vec_or_rho = _proj_rho(vec_or_rho, proj, j, n)
            else:
                vec_or_rho = apply_unitary(vec_or_rho, proj, [j], n)
            x, z = s ^ z, x
        if noisy:
            p = float(np.real(np.trace(vec_or_rho)))
        else:
            p = float(np.vdot(vec_or_rho, vec_or_rho).real)
        prob = p
        if p < 1e-14:
            continue
        # correction on the output qubit: apply X^x then Z^z
        corr = np.linalg.matrix_power(Zm, z) @ np.linalg.matrix_power(Xm, x)
        if noisy:
            out = core.reduced_dm(vec_or_rho / p, [n - 1], n)
            out = corr @ out @ corr.conj().T
            f = float(np.real(target.conj() @ out @ target))
        else:
            out = core.reduced_dm_pure(vec_or_rho / np.sqrt(p), [n - 1], n)
            out = corr @ out @ corr.conj().T
            f = float(np.real(target.conj() @ out @ target))
        total_fid += prob * f
        branches.append({"outcomes": "".join(map(str, outcomes)), "probability": prob, "fidelity": f,
                         "adapted_angles": adapted, "final_byproduct": {"x": x, "z": z}})
    min_f = min(b["fidelity"] for b in branches)
    return {
        "pattern": "1D cluster, XY-plane measurements with feed-forward",
        "angles": angles,
        "cluster_qubits": n,
        "target_unitary": _mat_json(_unitary_from_angles(angles)),
        "average_output_fidelity": total_fid,
        "minimum_branch_fidelity": min_f,
        "all_branches_correct": (not noisy) and min_f > 1 - 1e-9,
        "branches": branches[:64],
        "resources": {
            "qubits": n, "cz_gates": m, "hadamard_preparations": m, "measurements": m,
            "feed_forward_bits": m, "adaptive_depth": m,
            "equivalent_circuit": f"{m} applications of J(phi) = H P(-phi)",
        },
        "noise": noise or None,
        "limitations": [
            "Single logical qubit only (1D cluster); not a universal MBQC resource.",
            "Two-qubit gates via 2D cluster patterns are outside the implemented scope.",
        ],
    }


def _proj_rho(rho: np.ndarray, proj: np.ndarray, q: int, n: int) -> np.ndarray:
    t = rho.reshape((2,) * (2 * n))
    t = np.moveaxis(np.tensordot(proj, t, axes=([1], [q])), 0, q)
    t = np.moveaxis(np.tensordot(proj.conj(), t, axes=([1], [n + q])), 0, n + q)
    return t.reshape(2**n, 2**n)


def _unitary_from_angles(angles: list[float]) -> np.ndarray:
    u = np.eye(2, dtype=complex)
    for phi in angles:
        u = J(phi) @ u
    return u


def _mat_json(u: np.ndarray) -> list[list[list[float]]]:
    return [[[float(z.real), float(z.imag)] for z in row] for row in u]


def euler_angles_for(u: np.ndarray) -> list[float]:
    """Find 4 J-angles with J(a4)J(a3)J(a2)J(a1) = U up to phase (numerical solve).

    Any single-qubit unitary is a product of J(0)J(a)J(b)J(c) (Danos, Kashefi, Panangaden 2007);
    we solve for the angles numerically and report the residual.
    """
    from scipy.optimize import minimize

    def loss(x: np.ndarray) -> float:
        v = _unitary_from_angles([x[0], x[1], x[2], 0.0])
        return 1 - abs(np.trace(u.conj().T @ v)) / 2

    best = None
    rng = np.random.default_rng(0)
    for _ in range(12):
        r = minimize(loss, rng.uniform(0, 2 * np.pi, 3), method="BFGS")
        if best is None or r.fun < best.fun:
            best = r
        if best.fun < 1e-13:
            break
    assert best is not None
    return [float(best.x[0]), float(best.x[1]), float(best.x[2]), 0.0]
