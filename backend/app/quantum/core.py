"""Shared linear-algebra primitives for qubit systems.

Conventions (used everywhere in Q-ENTANGLE)
-------------------------------------------
* Qubit 0 is the **most significant** bit: basis index ``i = sum_k b_k 2**(n-1-k)``
  for the basis state ``|b_0 b_1 ... b_{n-1}>``. (Qiskit uses the opposite order;
  the verification layer converts explicitly.)
* State vectors are ``complex128`` NumPy arrays of length ``2**n``.
* Logarithms are base 2, so entropies are measured in bits (ebits for pure states).
* Eigenvalues within ``tol`` of zero are clipped to zero. Eigenvalues more negative
  than ``-tol`` raise :class:`NumericalError` rather than being silently clipped.
"""

from __future__ import annotations

import string
from collections.abc import Sequence
from itertools import combinations

import numpy as np

from app.core.errors import NumericalError, ValidationFailure

DEFAULT_TOL = 1e-9
CDTYPE = np.complex128


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------

def num_qubits_from_dim(dim: int) -> int:
    n = int(round(np.log2(dim))) if dim > 0 else -1
    if n < 1 or 2**n != dim:
        raise ValidationFailure(f"dimension {dim} is not a power of two >= 2", dimension=dim)
    return n


def as_ket(vec: Sequence[complex] | np.ndarray) -> np.ndarray:
    psi = np.asarray(vec, dtype=CDTYPE).reshape(-1)
    num_qubits_from_dim(psi.size)
    if not np.all(np.isfinite(psi)):
        raise ValidationFailure("state vector contains non-finite entries")
    return psi


def norm_squared(psi: np.ndarray) -> float:
    return float(np.vdot(psi, psi).real)


def normalize(psi: np.ndarray, tol: float = DEFAULT_TOL) -> np.ndarray:
    n2 = norm_squared(psi)
    if n2 < tol:
        raise ValidationFailure("cannot normalize the zero vector")
    return psi / np.sqrt(n2)


def is_normalized(psi: np.ndarray, tol: float = DEFAULT_TOL) -> bool:
    return abs(norm_squared(psi) - 1.0) <= tol


def ket_to_dm(psi: np.ndarray) -> np.ndarray:
    return np.outer(psi, psi.conj())


def density_checks(rho: np.ndarray, tol: float = DEFAULT_TOL) -> dict[str, object]:
    """Return the validity checks of a density matrix (does not raise)."""
    herm_dev = float(np.max(np.abs(rho - rho.conj().T))) if rho.size else 0.0
    tr = complex(np.trace(rho))
    ev = np.linalg.eigvalsh((rho + rho.conj().T) / 2)
    return {
        "dimension": int(rho.shape[0]),
        "hermiticity_deviation": herm_dev,
        "hermitian": herm_dev <= tol,
        "trace_real": tr.real,
        "trace_imag": tr.imag,
        "unit_trace": abs(tr - 1) <= tol,
        "min_eigenvalue": float(ev.min()),
        "positive_semidefinite": bool(ev.min() >= -tol),
        "tolerance": tol,
    }


def validate_density(rho: np.ndarray, tol: float = DEFAULT_TOL) -> np.ndarray:
    rho = np.asarray(rho, dtype=CDTYPE)
    if rho.ndim != 2 or rho.shape[0] != rho.shape[1]:
        raise ValidationFailure("density matrix must be square", shape=list(rho.shape))
    num_qubits_from_dim(rho.shape[0])
    c = density_checks(rho, tol)
    if not (c["hermitian"] and c["unit_trace"] and c["positive_semidefinite"]):
        raise ValidationFailure("invalid density matrix", checks=c)
    return rho


# ---------------------------------------------------------------------------
# Eigenvalue handling
# ---------------------------------------------------------------------------

def clean_spectrum(evals: np.ndarray, tol: float = DEFAULT_TOL) -> np.ndarray:
    """Clip tiny negative eigenvalues to zero; raise if a significant negative exists."""
    ev = np.real_if_close(np.asarray(evals)).real.astype(float)
    if ev.size and ev.min() < -max(tol, 1e-12) * 10:
        raise NumericalError(
            "density matrix has a significantly negative eigenvalue",
            min_eigenvalue=float(ev.min()),
            tolerance=tol,
        )
    ev = np.where(ev < tol, 0.0, ev)
    return ev


def entropy_from_spectrum(p: np.ndarray, tol: float = DEFAULT_TOL) -> float:
    p = clean_spectrum(p, tol)
    p = p[p > 0]
    return float(-np.sum(p * np.log2(p))) if p.size else 0.0


# ---------------------------------------------------------------------------
# Partial traces & bipartitions
# ---------------------------------------------------------------------------

def _check_subsystem(keep: Sequence[int], n: int) -> list[int]:
    k = sorted(set(int(q) for q in keep))
    if any(q < 0 or q >= n for q in k):
        raise ValidationFailure(f"subsystem {list(keep)} out of range for {n} qubits")
    return k


def bipartition_matrix(psi: np.ndarray, subsystem_a: Sequence[int], n: int) -> np.ndarray:
    """Reshape |psi> into the 2^|A| x 2^|B| coefficient matrix for the cut A|B."""
    a = _check_subsystem(subsystem_a, n)
    b = [q for q in range(n) if q not in a]
    t = psi.reshape((2,) * n).transpose(a + b)
    return t.reshape(2 ** len(a), 2 ** len(b))


def reduced_dm_pure(psi: np.ndarray, keep: Sequence[int], n: int) -> np.ndarray:
    """rho_A = Tr_B |psi><psi| computed as M M^dagger (O(2^n * 2^|A|))."""
    m = bipartition_matrix(psi, keep, n)
    return m @ m.conj().T


def reduced_dm(rho: np.ndarray, keep: Sequence[int], n: int) -> np.ndarray:
    """Partial trace of a density matrix, keeping qubits ``keep`` (in ascending order)."""
    k = _check_subsystem(keep, n)
    letters = string.ascii_letters
    if 2 * n > len(letters):
        raise ValidationFailure("too many qubits for einsum partial trace")
    row = list(letters[:n])
    col = list(letters[n : 2 * n])
    for q in range(n):
        if q not in k:
            col[q] = row[q]  # contract traced indices
    out = "".join(row[q] for q in k) + "".join(col[q] for q in k)
    t = rho.reshape((2,) * (2 * n))
    res = np.einsum("".join(row) + "".join(col) + "->" + out, t)
    d = 2 ** len(k)
    return res.reshape(d, d)


def schmidt_coefficients(psi: np.ndarray, subsystem_a: Sequence[int], n: int) -> np.ndarray:
    """Singular values (Schmidt coefficients, descending) across the cut A|B."""
    return np.linalg.svd(bipartition_matrix(psi, subsystem_a, n), compute_uv=False)


def schmidt_decomposition(psi: np.ndarray, subsystem_a: Sequence[int], n: int):
    m = bipartition_matrix(psi, subsystem_a, n)
    u, s, vh = np.linalg.svd(m, full_matrices=False)
    return u, s, vh


def schmidt_rank(coeffs: np.ndarray, tol: float = DEFAULT_TOL) -> int:
    # Schmidt coefficients are amplitudes; compare squared coefficients with tol.
    return int(np.sum(coeffs**2 > tol))


def partial_transpose(rho: np.ndarray, subsystem: Sequence[int], n: int) -> np.ndarray:
    s = _check_subsystem(subsystem, n)
    t = rho.reshape((2,) * (2 * n))
    axes = list(range(2 * n))
    for q in s:
        axes[q], axes[n + q] = axes[n + q], axes[q]
    d = 2**n
    return t.transpose(axes).reshape(d, d)


def all_bipartitions(n: int) -> list[tuple[int, ...]]:
    """Every cut A|B with |A| <= n/2, counted once (A containing qubit 0 when |A| = n/2)."""
    cuts: list[tuple[int, ...]] = []
    for size in range(1, n // 2 + 1):
        for a in combinations(range(n), size):
            if 2 * size == n and 0 not in a:
                continue  # complement already listed
            cuts.append(a)
    return cuts


def complement(a: Sequence[int], n: int) -> tuple[int, ...]:
    s = set(a)
    return tuple(q for q in range(n) if q not in s)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def fidelity_pure(psi: np.ndarray, phi: np.ndarray) -> float:
    return float(abs(np.vdot(psi, phi)) ** 2)


def fidelity_pure_mixed(psi: np.ndarray, rho: np.ndarray) -> float:
    return float(np.real(np.vdot(psi, rho @ psi)))


def permute_qubits(psi: np.ndarray, perm: Sequence[int], n: int) -> np.ndarray:
    """Return the state where new qubit ``k`` is old qubit ``perm[k]``."""
    return psi.reshape((2,) * n).transpose(list(perm)).reshape(-1)


def random_haar_state(n: int, rng: np.random.Generator) -> np.ndarray:
    v = rng.normal(size=2**n) + 1j * rng.normal(size=2**n)
    return (v / np.linalg.norm(v)).astype(CDTYPE)


def canonical_global_phase(psi: np.ndarray, tol: float = 1e-12) -> np.ndarray:
    """Fix the global phase so the first non-negligible amplitude is real positive."""
    idx = int(np.argmax(np.abs(psi) > np.sqrt(tol)))
    a = psi[idx]
    return psi * (abs(a) / a) if abs(a) > 0 else psi


def bits(index: int, n: int) -> str:
    return format(index, f"0{n}b")
