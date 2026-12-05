"""Single-qubit noise channels (Kraus representation) and the noise laboratory.

All channels are applied independently to each selected qubit (i.i.d. local
noise). These are *models*; they do not represent any particular device.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import core
from app.quantum.entanglement import measures as M

I2 = np.eye(2, dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
Z = np.diag([1, -1]).astype(complex)

CHANNEL_INFO = {
    "bit_flip": "rho -> (1-p) rho + p X rho X",
    "phase_flip": "rho -> (1-p) rho + p Z rho Z",
    "bit_phase_flip": "rho -> (1-p) rho + p Y rho Y",
    "depolarizing": "rho -> (1-p) rho + p I/2  (Kraus: sqrt(1-3p/4) I, sqrt(p/4) X, Y, Z)",
    "amplitude_damping": "Kraus K0 = [[1,0],[0,sqrt(1-g)]], K1 = [[0,sqrt(g)],[0,0]]",
    "phase_damping": "Kraus K0 = [[1,0],[0,sqrt(1-l)]], K1 = [[0,0],[0,sqrt(l)]]",
}


def kraus(channel: str, p: float) -> list[np.ndarray]:
    if not 0 <= p <= 1:
        raise ValidationFailure("noise strength must lie in [0, 1]", p=p)
    if channel == "bit_flip":
        return [np.sqrt(1 - p) * I2, np.sqrt(p) * X]
    if channel == "phase_flip":
        return [np.sqrt(1 - p) * I2, np.sqrt(p) * Z]
    if channel == "bit_phase_flip":
        return [np.sqrt(1 - p) * I2, np.sqrt(p) * Y]
    if channel == "depolarizing":
        return [np.sqrt(1 - 3 * p / 4) * I2, np.sqrt(p / 4) * X, np.sqrt(p / 4) * Y, np.sqrt(p / 4) * Z]
    if channel == "amplitude_damping":
        return [np.array([[1, 0], [0, np.sqrt(1 - p)]], dtype=complex), np.array([[0, np.sqrt(p)], [0, 0]], dtype=complex)]
    if channel == "phase_damping":
        return [np.array([[1, 0], [0, np.sqrt(1 - p)]], dtype=complex), np.array([[0, 0], [0, np.sqrt(p)]], dtype=complex)]
    raise ValidationFailure(f"unknown channel '{channel}'", supported=list(CHANNEL_INFO))


def apply_1q_channel(rho: np.ndarray, ks: list[np.ndarray], q: int, n: int) -> np.ndarray:
    """rho -> sum_k K_k rho K_k^dagger acting on qubit q."""
    t = rho.reshape((2,) * (2 * n))
    out = np.zeros_like(t)
    for k in ks:
        a = np.moveaxis(np.tensordot(k, t, axes=([1], [q])), 0, q)
        a = np.moveaxis(np.tensordot(k.conj(), a, axes=([1], [n + q])), 0, n + q)
        out += a
    return out.reshape(2**n, 2**n)


def apply_noise(rho: np.ndarray, channel: str, p: float, qubits: Sequence[int] | None, n: int) -> np.ndarray:
    ks = kraus(channel, p)
    for q in qubits if qubits is not None else range(n):
        rho = apply_1q_channel(rho, ks, int(q), n)
    return rho


def gme_fidelity_witness_bound(psi: np.ndarray, n: int, tol: float = 1e-12) -> float:
    """alpha = max over bipartitions of the largest squared Schmidt coefficient.

    For the projector witness W = alpha*1 - |psi><psi| (Bourennane et al., PRL 92, 087902 (2004)),
    F = <psi|rho|psi> > alpha certifies genuine multipartite entanglement of rho.
    """
    return max(float(core.schmidt_coefficients(psi, cut, n)[0] ** 2) for cut in core.all_bipartitions(n))


def noise_sweep(psi: np.ndarray, channel: str, strengths: Sequence[float], qubits: Sequence[int] | None = None,
                cut: Sequence[int] | None = None, tol: float = 1e-9, include_all_cuts: bool = True,
                teleport_pair: tuple[int, int] | None = None) -> dict[str, Any]:
    n = core.num_qubits_from_dim(psi.size)
    cut = list(cut) if cut is not None else list(range(n // 2)) or [0]
    rho0 = core.ket_to_dm(psi)
    alpha = gme_fidelity_witness_bound(psi, n) if n >= 2 else 1.0
    cuts = core.all_bipartitions(n) if include_all_cuts and n <= 8 else [tuple(cut)]
    rows = []
    for p in strengths:
        rho = apply_noise(rho0, channel, float(p), qubits, n)
        fid = core.fidelity_pure_mixed(psi, rho)
        negs = {",".join(map(str, c)): M.negativity(rho, c, n) for c in cuts} if n >= 2 else {}
        row: dict[str, Any] = {
            "p": float(p),
            "fidelity": fid,
            "purity": M.purity(rho),
            "entropy_A": M.von_neumann_entropy(core.reduced_dm(rho, cut, n), tol),
            "global_entropy": M.von_neumann_entropy(rho, tol),
            "negativity": M.negativity(rho, cut, n) if n >= 2 else 0.0,
            "log_negativity": M.log_negativity(rho, cut, n) if n >= 2 else 0.0,
            "min_negativity_all_cuts": min(negs.values()) if negs else 0.0,
            "npt_all_cuts": bool(negs) and all(v > 1e-9 for v in negs.values()),
            "gme_witnessed": fid > alpha + 1e-12,
        }
        if teleport_pair is not None:
            from app.quantum.experiments.teleportation import assisted_fully_entangled_fraction

            r = assisted_fully_entangled_fraction(rho, n, teleport_pair[0], teleport_pair[1], is_density=True)
            row["teleportation_fidelity"] = r["average_teleportation_fidelity"]
        rows.append(row)
    return {
        "channel": channel,
        "channel_definition": CHANNEL_INFO[channel],
        "qubits": list(qubits) if qubits is not None else list(range(n)),
        "cut": cut,
        "gme_witness_alpha": alpha,
        "results": rows,
        "notes": [
            "Simulated i.i.d. local noise; a model, not a specific physical device.",
            "entropy_A of a mixed global state mixes classical and quantum correlations; use negativity for entanglement.",
            "npt_all_cuts certifies entanglement across every bipartition, which does NOT by itself imply GME.",
            "gme_witnessed uses the projector witness alpha - |psi><psi| (sufficient, not necessary).",
        ],
    }
