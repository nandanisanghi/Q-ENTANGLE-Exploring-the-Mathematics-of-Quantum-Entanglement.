"""Entanglement measures with explicit definitions, tolerances and limitations.

Every public measure returns a :class:`MetricResult` that carries its definition,
formula (LaTeX), assumptions, value, interpretation and limitations, so the API
and the UI can display *how* a number was obtained, not just the number.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import core
from app.quantum.core import DEFAULT_TOL


@dataclass
class MetricResult:
    metric: str
    value: Any
    definition: str
    formula: str
    assumptions: list[str]
    interpretation: str
    limitations: list[str]
    method: str
    tolerance: float
    subsystem: list[int] | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["value"] = _jsonable(self.value)
        d["extra"] = {k: _jsonable(v) for k, v in self.extra.items()}
        return d


def _jsonable(v: Any) -> Any:
    if isinstance(v, np.ndarray):
        if np.iscomplexobj(v):
            return {"real": v.real.tolist(), "imag": v.imag.tolist()}
        return v.tolist()
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, complex):
        return {"real": v.real, "imag": v.imag}
    return v


# ---------------------------------------------------------------------------
# Scalar functions (no metadata) -- used internally and by the verifier
# ---------------------------------------------------------------------------

def von_neumann_entropy(rho: np.ndarray, tol: float = DEFAULT_TOL) -> float:
    return core.entropy_from_spectrum(np.linalg.eigvalsh((rho + rho.conj().T) / 2), tol)


def purity(rho: np.ndarray) -> float:
    return float(np.real(np.trace(rho @ rho)))


def linear_entropy(rho: np.ndarray) -> float:
    return 1.0 - purity(rho)


def trace_norm_hermitian(m: np.ndarray) -> float:
    return float(np.sum(np.abs(np.linalg.eigvalsh((m + m.conj().T) / 2))))


def negativity(rho: np.ndarray, subsystem: Sequence[int], n: int) -> float:
    pt = core.partial_transpose(rho, subsystem, n)
    return max(0.0, (trace_norm_hermitian(pt) - 1.0) / 2.0)


def log_negativity(rho: np.ndarray, subsystem: Sequence[int], n: int) -> float:
    pt = core.partial_transpose(rho, subsystem, n)
    return float(np.log2(max(trace_norm_hermitian(pt), 1.0)))


def negativity_pure(schmidt: np.ndarray) -> float:
    """For pure states ||rho^{T_A}||_1 = (sum_i s_i)^2 (s_i Schmidt coefficients)."""
    return max(0.0, (float(np.sum(schmidt)) ** 2 - 1) / 2)


SY_SY = np.kron(np.array([[0, -1j], [1j, 0]]), np.array([[0, -1j], [1j, 0]]))


def concurrence(rho: np.ndarray) -> float:
    """Wootters concurrence of a two-qubit density matrix."""
    if rho.shape != (4, 4):
        raise ValidationFailure("concurrence is defined here for two-qubit states only")
    r = rho @ SY_SY @ rho.conj() @ SY_SY
    ev = np.sqrt(np.clip(np.sort(np.real(np.linalg.eigvals(r)))[::-1], 0, None))
    return float(max(0.0, ev[0] - ev[1] - ev[2] - ev[3]))


def mutual_information(rho: np.ndarray, a: Sequence[int], b: Sequence[int], n: int, tol: float = DEFAULT_TOL) -> float:
    a, b = sorted(a), sorted(b)
    if set(a) & set(b):
        raise ValidationFailure("subsystems for mutual information must be disjoint")
    ab = sorted(a + b)
    s_a = von_neumann_entropy(core.reduced_dm(rho, a, n), tol)
    s_b = von_neumann_entropy(core.reduced_dm(rho, b, n), tol)
    s_ab = von_neumann_entropy(core.reduced_dm(rho, ab, n), tol)
    return s_a + s_b - s_ab


def collective_spin_ops(n: int) -> list[np.ndarray]:
    """J_x, J_y, J_z = (1/2) sum_k sigma^{(k)} as dense 2^n x 2^n matrices (n <= 10)."""
    paulis = [np.array([[0, 1], [1, 0]]), np.array([[0, -1j], [1j, 0]]), np.diag([1, -1])]
    ops = []
    for p in paulis:
        j = np.zeros((2**n, 2**n), dtype=complex)
        for k in range(n):
            j += np.kron(np.kron(np.eye(2**k), p), np.eye(2 ** (n - k - 1)))
        ops.append(j / 2)
    return ops


def qfi_matrix(rho_or_psi: np.ndarray, gens: list[np.ndarray], pure: bool, tol: float = DEFAULT_TOL) -> np.ndarray:
    m = len(gens)
    f = np.zeros((m, m))
    if pure:
        psi = rho_or_psi
        mean = [np.vdot(psi, g @ psi) for g in gens]
        for a in range(m):
            for b in range(m):
                anti = np.vdot(psi, (gens[a] @ gens[b] + gens[b] @ gens[a]) @ psi) / 2
                f[a, b] = 4 * np.real(anti - mean[a] * mean[b])
        return f
    lam, vec = np.linalg.eigh(rho_or_psi)
    lam = np.where(lam < tol, 0.0, lam)
    gm = [vec.conj().T @ g @ vec for g in gens]
    den = lam[:, None] + lam[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.where(den > tol, 2 * (lam[:, None] - lam[None, :]) ** 2 / np.where(den > tol, den, 1), 0.0)
    for a in range(m):
        for b in range(m):
            f[a, b] = float(np.sum(w * np.real(gm[a] * gm[b].T)))
    return f


# ---------------------------------------------------------------------------
# Metric wrappers with documentation
# ---------------------------------------------------------------------------

def _state_parts(state: np.ndarray, tol: float) -> tuple[np.ndarray | None, np.ndarray | None, int]:
    if state.ndim == 1:
        return state, None, core.num_qubits_from_dim(state.size)
    return None, state, core.num_qubits_from_dim(state.shape[0])


def reduced_density_matrix(state: np.ndarray, subsystem: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    r = core.reduced_dm_pure(psi, subsystem, n) if psi is not None else core.reduced_dm(rho, subsystem, n)  # type: ignore[arg-type]
    return MetricResult(
        "reduced_density_matrix", r,
        "Partial trace over the complement of subsystem A.",
        r"\rho_A = \mathrm{Tr}_B\,\rho",
        ["Qubit 0 is the most significant bit.", "Input is a valid normalized state."],
        "Describes all measurement statistics available to an observer holding only A.",
        ["Dense representation: memory grows as 4^{|A|}."],
        "reshape + contraction (M M^dagger for pure input; einsum for mixed input)", tol, sorted(subsystem),
        extra={"checks": core.density_checks(r, max(tol, 1e-8))},
    )


def entropy_metric(state: np.ndarray, subsystem: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    if psi is not None:
        s = core.schmidt_coefficients(psi, subsystem, n)
        spectrum = s**2
        method = "Schmidt coefficients via SVD of the reshaped state (lambda_i = s_i^2)"
    else:
        spectrum = np.linalg.eigvalsh(core.reduced_dm(rho, subsystem, n))  # type: ignore[arg-type]
        method = "eigenvalues of the reduced density matrix (Hermitian eigensolver)"
    val = core.entropy_from_spectrum(spectrum, tol)
    lims = ["Eigenvalues below tolerance are treated as exactly zero."]
    if psi is None:
        lims.append("For mixed global states S(rho_A) is NOT an entanglement measure (it also counts classical mixing).")
    return MetricResult(
        "von_neumann_entropy", val,
        "Von Neumann entropy of the reduced state of subsystem A (base 2).",
        r"S(\rho_A) = -\mathrm{Tr}(\rho_A \log_2 \rho_A) = -\sum_i \lambda_i \log_2 \lambda_i",
        ["Global state is pure for S(rho_A) to be the entanglement entropy."],
        f"{val:.6g} ebits of entanglement across the cut (pure global state); max possible is {min(len(subsystem), n - len(subsystem))}.",
        lims, method, tol, sorted(subsystem), extra={"spectrum": np.sort(core.clean_spectrum(spectrum, tol))[::-1]},
    )


def purity_metric(state: np.ndarray, subsystem: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    r = core.reduced_dm_pure(psi, subsystem, n) if psi is not None else core.reduced_dm(rho, subsystem, n)  # type: ignore[arg-type]
    p = purity(r)
    d = 2 ** len(subsystem)
    return MetricResult(
        "purity", p, "Purity of the reduced state.", r"P(\rho_A)=\mathrm{Tr}(\rho_A^2)",
        ["Valid density matrix."],
        f"Purity ranges from 1/{d} (maximally mixed) to 1 (pure). Value {p:.6g}.",
        ["Basis-independent but not an entanglement monotone for mixed global states."],
        "trace of matrix square", tol, sorted(subsystem), extra={"linear_entropy": 1 - p, "minimum": 1 / d},
    )


def linear_entropy_metric(state: np.ndarray, subsystem: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    pm = purity_metric(state, subsystem, tol)
    return MetricResult(
        "linear_entropy", 1 - pm.value, "Linear entropy (impurity) of the reduced state.", r"S_L(\rho_A) = 1-\mathrm{Tr}(\rho_A^2)",
        ["Valid density matrix."], "0 for a pure reduced state (no entanglement across the cut if globally pure).",
        ["Unnormalised convention (not multiplied by d/(d-1))."], "1 - purity", tol, sorted(subsystem),
    )


def schmidt_metric(state: np.ndarray, subsystem: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    if psi is None:
        raise ValidationFailure("Schmidt decomposition requires a pure state vector")
    u, s, vh = core.schmidt_decomposition(psi, subsystem, n)
    rank = core.schmidt_rank(s, tol)
    return MetricResult(
        "schmidt_decomposition", s[:rank],
        "Schmidt decomposition across the bipartition A|B.",
        r"|\psi\rangle = \sum_{i=1}^{r} s_i\, |u_i\rangle_A |v_i\rangle_B,\; s_i>0,\; \sum_i s_i^2 = 1",
        ["Pure global state."],
        f"Schmidt rank r = {rank}; r = 1 iff the state is a product across this cut.",
        ["Rank determined with threshold s_i^2 > tol; near-degenerate tiny coefficients may be misjudged."],
        "singular value decomposition (LAPACK gesdd)", tol, sorted(subsystem),
        extra={"schmidt_rank": rank, "all_singular_values": s, "basis_a": u[:, :rank].T, "basis_b": vh[:rank]},
    )


def negativity_metric(state: np.ndarray, subsystem: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    if psi is not None:
        s = core.schmidt_coefficients(psi, subsystem, n)
        val = negativity_pure(s)
        ln = float(2 * np.log2(max(float(np.sum(s)), 1.0)))
        method = "pure-state identity ||rho^{T_A}||_1 = (sum_i s_i)^2 (no 4^n matrix formed)"
    else:
        val = negativity(rho, subsystem, n)  # type: ignore[arg-type]
        ln = log_negativity(rho, subsystem, n)  # type: ignore[arg-type]
        method = "eigenvalues of the partial transpose"
    return MetricResult(
        "negativity", val, "Negativity (Vidal & Werner 2002).", r"N(\rho) = \frac{\|\rho^{T_A}\|_1 - 1}{2}",
        ["Valid density matrix."],
        "N > 0 certifies entanglement across A|B (NPT). N = 0 does not certify separability beyond 2x2 / 2x3.",
        ["PPT entangled (bound entangled) states have N = 0.", "Dense partial transpose limited to small n for mixed input."],
        method, tol, sorted(subsystem), extra={"log_negativity": ln},
    )


def concurrence_metric(state: np.ndarray, tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    if n != 2:
        raise ValidationFailure("concurrence is only supported for two-qubit states", num_qubits=n)
    r = core.ket_to_dm(psi) if psi is not None else rho
    c = concurrence(r)  # type: ignore[arg-type]
    return MetricResult(
        "concurrence", c, "Wootters concurrence for two qubits.",
        r"C(\rho)=\max(0,\lambda_1-\lambda_2-\lambda_3-\lambda_4),\ \lambda_i=\sqrt{\mathrm{eig}(\rho\tilde\rho)}\downarrow,\ \tilde\rho=(\sigma_y\otimes\sigma_y)\rho^*(\sigma_y\otimes\sigma_y)",
        ["Exactly two qubits."], "C = 0 separable, C = 1 maximally entangled.",
        ["Only defined here for 2 qubits; use pairwise reduced states for larger systems."],
        "Wootters formula (eigenvalues of rho rho~)", tol, [0, 1],
    )


def mutual_information_metric(state: np.ndarray, a: Sequence[int], b: Sequence[int], tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    r = core.ket_to_dm(psi) if psi is not None else rho
    if n > 10:
        raise ValidationFailure("mutual information on dense matrices limited to 10 qubits")
    val = mutual_information(r, a, b, n, tol)  # type: ignore[arg-type]
    return MetricResult(
        "mutual_information", val, "Quantum mutual information between disjoint subsystems A and B.",
        r"I(A{:}B) = S(\rho_A)+S(\rho_B)-S(\rho_{AB})", ["Disjoint subsystems."],
        "Total (classical + quantum) correlations; I = 0 iff rho_AB = rho_A (x) rho_B.",
        ["Not an entanglement measure by itself."], "entropies of reduced states", tol, sorted(set(a) | set(b)),
        extra={"a": sorted(a), "b": sorted(b)},
    )


def qfi_metric(state: np.ndarray, tol: float = DEFAULT_TOL) -> MetricResult:
    psi, rho, n = _state_parts(state, tol)
    if n > 10:
        raise ValidationFailure("QFI with collective generators limited to 10 qubits")
    gens = collective_spin_ops(n)
    pure = psi is not None
    f = qfi_matrix(psi if pure else rho, gens, pure, tol)  # type: ignore[arg-type]
    w, v = np.linalg.eigh((f + f.T) / 2)
    fmax = float(w[-1])
    return MetricResult(
        "quantum_fisher_information", fmax,
        "Quantum Fisher information for collective rotations J_n = (1/2) sum_k n . sigma^(k), maximised over the unit direction n.",
        r"F_Q[\rho, J_{\vec n}] = 2\sum_{i,j}\frac{(\lambda_i-\lambda_j)^2}{\lambda_i+\lambda_j}|\langle i|J_{\vec n}|j\rangle|^2;\ \max_{\vec n} F_Q = \lambda_{\max}(F)",
        ["Linear (collective) generators only; phase-estimation setting."],
        f"F_Q/N = {fmax / n:.4g}. F_Q > N witnesses entanglement useful for sub-shot-noise phase estimation "
        "(Pezze & Smerzi 2009); F_Q = N^2 is the Heisenberg limit (attained by GHZ).",
        ["Generator family restricted to collective linear rotations.", "F_Q <= N does not imply separability."],
        "QFI matrix of (J_x,J_y,J_z) and its largest eigenvalue", tol, list(range(n)),
        extra={"qfi_matrix": f, "optimal_direction": v[:, -1], "normalized": fmax / n, "witnesses_entanglement": fmax > n + 1e-9},
    )
