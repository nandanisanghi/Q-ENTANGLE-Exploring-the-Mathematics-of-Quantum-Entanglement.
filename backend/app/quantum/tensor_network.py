"""Matrix-product-state (MPS) circuit simulator for structured, low-entanglement states.

Complexity is O(n * chi^3) per gate, where chi is the bond dimension. This is NOT an
unlimited-qubit simulator: chi grows up to 2^{n/2} for highly entangled states, and
truncation (``max_bond``/``cutoff``) introduces an error that is reported as the
discarded weight. Exact only when no truncation occurred.

Non-adjacent two-qubit gates are routed with SWAP chains. Three-qubit gates are
not supported in MPS mode.

If ``quimb`` is importable, :func:`quimb_cross_check` compares bond entropies.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.errors import ResourceLimitExceeded, ValidationFailure
from app.quantum.state_generation.circuits import Circuit, gate_matrix

SWAP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=complex)


class MPS:
    def __init__(self, n: int, max_bond: int = 64, cutoff: float = 1e-12) -> None:
        self.n = n
        self.max_bond = max_bond
        self.cutoff = cutoff
        self.tensors = [np.zeros((1, 2, 1), dtype=complex) for _ in range(n)]
        for t in self.tensors:
            t[0, 0, 0] = 1
        self.center = 0
        self.discarded_weight = 0.0
        self.max_bond_reached = 1

    # canonical-form management -------------------------------------------
    def _move_center(self, k: int) -> None:
        while self.center < k:
            c = self.center
            a = self.tensors[c]
            l, d, r = a.shape
            q, rr = np.linalg.qr(a.reshape(l * d, r))
            self.tensors[c] = q.reshape(l, d, -1)
            self.tensors[c + 1] = np.tensordot(rr, self.tensors[c + 1], axes=([1], [0]))
            self.center += 1
        while self.center > k:
            c = self.center
            a = self.tensors[c]
            l, d, r = a.shape
            q, rr = np.linalg.qr(a.reshape(l, d * r).T)
            self.tensors[c] = q.T.reshape(-1, d, r)
            self.tensors[c - 1] = np.tensordot(self.tensors[c - 1], rr.T, axes=([2], [0]))
            self.center -= 1

    # gates -----------------------------------------------------------------
    def apply_1q(self, u: np.ndarray, q: int) -> None:
        self.tensors[q] = np.einsum("ij,ajb->aib", u, self.tensors[q])

    def apply_2q_adjacent(self, u: np.ndarray, k: int) -> None:
        """Apply 4x4 unitary on (k, k+1) (k is the more significant qubit)."""
        self._move_center(k)
        a, b = self.tensors[k], self.tensors[k + 1]
        theta = np.einsum("aib,bjc->aijc", a, b)
        g = u.reshape(2, 2, 2, 2)
        theta = np.einsum("ijkl,aklc->aijc", g, theta)
        l, _, _, r = theta.shape
        uu, s, vh = np.linalg.svd(theta.reshape(l * 2, 2 * r), full_matrices=False)
        keep = int(np.sum(s > self.cutoff)) or 1
        keep = min(keep, self.max_bond)
        self.discarded_weight += float(np.sum(s[keep:] ** 2))
        s = s[:keep] / np.linalg.norm(s[:keep])
        self.tensors[k] = uu[:, :keep].reshape(l, 2, keep)
        self.tensors[k + 1] = (np.diag(s) @ vh[:keep]).reshape(keep, 2, r)
        self.center = k + 1
        self.max_bond_reached = max(self.max_bond_reached, keep)

    def apply_2q(self, u: np.ndarray, q1: int, q2: int) -> None:
        if abs(q1 - q2) == 1:
            if q1 < q2:
                self.apply_2q_adjacent(u, q1)
            else:
                self.apply_2q_adjacent(SWAP @ u @ SWAP, q2)
            return
        # route q2 next to q1 with swaps, apply, route back
        step = 1 if q2 > q1 else -1
        pos = q2
        while abs(pos - q1) > 1:
            lo = min(pos, pos - step)
            self.apply_2q_adjacent(SWAP, lo)
            pos -= step
        self.apply_2q(u, q1, pos)
        while pos != q2:
            lo = min(pos, pos + step)
            self.apply_2q_adjacent(SWAP, lo)
            pos += step

    # analysis --------------------------------------------------------------
    def bond_spectra(self) -> list[np.ndarray]:
        """Schmidt coefficients across each contiguous cut [0..k] | [k+1..n-1]."""
        self._move_center(self.n - 1)
        out: list[np.ndarray] = [np.array([])] * (self.n - 1)
        for k in range(self.n - 1, 0, -1):
            a = self.tensors[k]
            l, d, r = a.shape
            uu, s, vh = np.linalg.svd(a.reshape(l, d * r), full_matrices=False)
            out[k - 1] = s
            self.tensors[k] = vh.reshape(-1, d, r)
            self.tensors[k - 1] = np.tensordot(self.tensors[k - 1], uu * s, axes=([2], [0]))
            self.center = k - 1
        return out

    def to_dense(self) -> np.ndarray:
        v = self.tensors[0]
        for t in self.tensors[1:]:
            v = np.tensordot(v, t, axes=([-1], [0]))
        return v.reshape(-1)

    def memory_bytes(self) -> int:
        return int(sum(t.size for t in self.tensors) * 16)


def simulate_mps(circuit: Circuit, max_bond: int = 64, cutoff: float = 1e-12, max_qubits: int = 128) -> dict[str, Any]:
    n = circuit.num_qubits
    if n > max_qubits:
        raise ResourceLimitExceeded(f"MPS mode limited to {max_qubits} qubits")
    est = n * max_bond * max_bond * 2 * 16 / 2**20
    if est > 512:
        raise ResourceLimitExceeded(f"MPS worst-case memory {est:.0f} MB exceeds 512 MB; lower max_bond")
    mps = MPS(n, max_bond, cutoff)
    for g in circuit.gates:
        u = gate_matrix(g)
        if len(g.qubits) == 1:
            mps.apply_1q(u, g.qubits[0])
        elif len(g.qubits) == 2:
            mps.apply_2q(u, g.qubits[0], g.qubits[1])
        else:
            raise ValidationFailure(f"gate '{g.name}' on {len(g.qubits)} qubits is not supported in MPS mode")
    spectra = mps.bond_spectra()
    ent = []
    for s in spectra:
        p = s**2
        p = p[p > 1e-14]
        ent.append(float(-np.sum(p * np.log2(p))))
    return {
        "num_qubits": n,
        "bond_dimensions": [int(np.sum(s**2 > 1e-14)) for s in spectra],
        "contiguous_cut_entropies": ent,
        "max_bond_reached": mps.max_bond_reached,
        "max_bond_allowed": max_bond,
        "discarded_weight": mps.discarded_weight,
        "exact": mps.discarded_weight < 1e-12,
        "memory_bytes": mps.memory_bytes(),
        "notes": [
            "Entropies are for contiguous cuts only (MPS bonds).",
            "If discarded_weight > 0 the state was truncated; results are approximate (fidelity >= 1 - discarded_weight is NOT guaranteed in general, it is an indicator).",
        ],
        "_mps": mps,
    }


def quimb_available() -> bool:
    try:
        import quimb.tensor  # noqa: F401

        return True
    except Exception:
        return False
