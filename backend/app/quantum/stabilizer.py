"""Stabilizer and graph-state formalism.

Binary (symplectic) representation: a Pauli on n qubits is a pair of bit-masks
``(x, z)`` and denotes the Hermitian operator ``i^{x.z} X^x Z^z`` (so (1,1) = Y).
Bit-mask convention matches :mod:`app.quantum.core`: qubit k <-> bit (n-1-k).

Exact methods implemented here (integer/GF(2) arithmetic):
  * graph-state entanglement entropy = GF(2) cut-rank (Hein, Eisert, Briegel 2004),
  * reduction of a stabilizer tableau to an LC-equivalent graph (Van den Nest,
    Dehaene, De Moor 2004),
  * local-Clifford (LC) equivalence of graph states via the linear GF(2) system of
    Van den Nest, Dehaene, De Moor, PRA 70, 034302 (2004), solved by nullspace
    enumeration (bounded: gives up and reports *unknown* above a solution-space
    dimension cap).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import product
from typing import Any

import networkx as nx
import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import gf2
from app.quantum.core import CDTYPE, DEFAULT_TOL

PAULI_CHARS = {(0, 0): "I", (1, 0): "X", (0, 1): "Z", (1, 1): "Y"}
CHAR_BITS = {v: k for k, v in PAULI_CHARS.items()}


# ---------------------------------------------------------------------------
# Pauli strings
# ---------------------------------------------------------------------------

def parse_pauli(s: str) -> tuple[int, np.ndarray, np.ndarray]:
    """Parse '+XZI' / '-YY' / 'XZ' into (sign, x-bits, z-bits) with bits indexed by qubit."""
    s = s.strip().upper()
    sign = 1
    if s and s[0] in "+-":
        sign = -1 if s[0] == "-" else 1
        s = s[1:]
    if not s or any(ch not in CHAR_BITS for ch in s):
        raise ValidationFailure(f"invalid Pauli string '{s}'")
    xb = np.array([CHAR_BITS[ch][0] for ch in s], dtype=np.uint8)
    zb = np.array([CHAR_BITS[ch][1] for ch in s], dtype=np.uint8)
    return sign, xb, zb


def pauli_string(xb: Any, zb: Any, sign: int = 1) -> str:
    return ("+" if sign > 0 else "-") + "".join(PAULI_CHARS[(int(a), int(b))] for a, b in zip(xb, zb, strict=True))


def bits_to_mask(b: Any) -> int:
    n = len(b)
    return sum(int(v) << (n - 1 - k) for k, v in enumerate(b))


def mask_to_bits(m: int, n: int) -> np.ndarray:
    return np.array([(m >> (n - 1 - k)) & 1 for k in range(n)], dtype=np.uint8)


def apply_pauli(psi: np.ndarray, xb: Any, zb: Any, n: int) -> np.ndarray:
    """Return P|psi> for the Hermitian Pauli P = i^{x.z} X^x Z^z."""
    x, z = bits_to_mask(xb), bits_to_mask(zb)
    idx = np.arange(2**n)
    src = idx ^ x
    signs = 1 - 2 * (np.bitwise_count(src & z) & 1).astype(np.int64)
    phase = 1j ** (int(np.dot(np.asarray(xb, int), np.asarray(zb, int))) % 4)
    return phase * signs * psi[src]


def pauli_matrix(xb: Any, zb: Any) -> np.ndarray:
    mats = {"I": np.eye(2), "X": np.array([[0, 1], [1, 0]]), "Y": np.array([[0, -1j], [1j, 0]]), "Z": np.diag([1, -1])}
    out = np.array([[1.0 + 0j]])
    for a, b in zip(xb, zb, strict=True):
        out = np.kron(out, mats[PAULI_CHARS[(int(a), int(b))]])
    return out.astype(CDTYPE)


def symplectic_product(x1, z1, x2, z2) -> int:
    return int((np.dot(x1, z2) + np.dot(z1, x2)) % 2)


# ---------------------------------------------------------------------------
# Pauli spectrum of a pure state (fast Walsh-Hadamard approach, O(n 4^n))
# ---------------------------------------------------------------------------

def _wht(a: np.ndarray, n: int) -> np.ndarray:
    """Walsh-Hadamard transform along the last axis (length 2**n)."""
    lead = a.shape[:-1]
    t = a.reshape(lead + (2,) * n)
    h = np.array([[1, 1], [1, -1]], dtype=a.dtype)
    for ax in range(n):
        t = np.moveaxis(np.tensordot(t, h, axes=([len(lead) + ax], [0])), -1, len(lead) + ax)
    return t.reshape(lead + (2**n,))


MAX_PAULI_SPECTRUM_QUBITS = 10


def pauli_spectrum(psi: np.ndarray, n: int) -> np.ndarray:
    """Matrix E[x, z] = <psi| i^{x.z} X^x Z^z |psi> (real) for all 4^n Paulis."""
    if n > MAX_PAULI_SPECTRUM_QUBITS:
        raise ValidationFailure(f"Pauli spectrum limited to {MAX_PAULI_SPECTRUM_QUBITS} qubits")
    N = 2**n
    idx = np.arange(N)
    f = np.conj(psi[idx[:, None] ^ idx[None, :]]) * psi[None, :]  # f[x, j]
    e = _wht(f, n)  # e[x, z] = <psi|X^x Z^z|psi>
    xz = np.bitwise_count(idx[:, None] & idx[None, :]).astype(np.int64)
    e = e * (1j ** (xz % 4))
    return np.real_if_close(e, tol=1e6).real if np.max(np.abs(e.imag)) < 1e-8 else e.real


def stabilizer_renyi_entropy(psi: np.ndarray, n: int) -> float:
    """M_2 = -log2( sum_P <P>^4 / 2^n ) (Leone, Oliviero, Hamma, PRL 128, 050402 (2022)).

    Zero iff psi is a stabilizer state; a faithful nonstabilizerness ("magic") monotone
    for pure states.
    """
    e = pauli_spectrum(psi, n)
    val = float(np.sum(e**4) / 2**n)
    return float(max(0.0, -np.log2(val)))


def stabilizer_group(psi: np.ndarray, n: int, tol: float = 1e-7) -> list[tuple[int, int, int]]:
    """All Paulis (x_mask, z_mask, sign) with <P> = +-1 (within tol)."""
    e = pauli_spectrum(psi, n)
    xs, zs = np.nonzero(np.abs(np.abs(e) - 1) < tol)
    return [(int(x), int(z), int(np.sign(e[x, z]))) for x, z in zip(xs, zs, strict=True)]


def is_stabilizer_state(psi: np.ndarray, n: int, tol: float = 1e-7) -> bool:
    return len(stabilizer_group(psi, n, tol)) == 2**n


def stabilizer_generators(psi: np.ndarray, n: int, tol: float = 1e-7) -> list[str] | None:
    """Independent generating set of the stabilizer group, or None if not a stabilizer state."""
    group = stabilizer_group(psi, n, tol)
    if len(group) != 2**n:
        return None
    rows: list[np.ndarray] = []
    gens: list[str] = []
    for x, z, s in sorted(group, key=lambda t: (bin(t[0]).count("1") + bin(t[1]).count("1"), t)):
        if x == 0 and z == 0:
            continue
        v = np.concatenate([mask_to_bits(x, n), mask_to_bits(z, n)])
        if gf2.rank(np.array(rows + [v])) > len(rows):
            rows.append(v)
            gens.append(pauli_string(mask_to_bits(x, n), mask_to_bits(z, n), s))
        if len(rows) == n:
            break
    return gens


def tableau_from_strings(gens: Sequence[str]) -> tuple[np.ndarray, np.ndarray, list[int]]:
    parsed = [parse_pauli(g) for g in gens]
    n = len(parsed[0][1])
    if any(len(p[1]) != n for p in parsed):
        raise ValidationFailure("all generators must act on the same number of qubits")
    X = np.array([p[1] for p in parsed], dtype=np.uint8)
    Z = np.array([p[2] for p in parsed], dtype=np.uint8)
    return X, Z, [p[0] for p in parsed]


def validate_generators(gens: Sequence[str]) -> int:
    X, Z, _ = tableau_from_strings(gens)
    m, n = X.shape
    if m != n:
        raise ValidationFailure(f"need exactly n={n} generators for a pure stabilizer state, got {m}")
    for i in range(m):
        for j in range(i + 1, m):
            if symplectic_product(X[i], Z[i], X[j], Z[j]):
                raise ValidationFailure(f"generators {gens[i]} and {gens[j]} anticommute")
    if gf2.rank(np.concatenate([X, Z], axis=1)) != n:
        raise ValidationFailure("generators are not independent")
    return n


def state_from_generators(gens: Sequence[str]) -> np.ndarray:
    """Unique (up to phase) +1 common eigenstate, via projection Prod (I + s_j P_j)/2."""
    n = validate_generators(gens)
    X, Z, signs = tableau_from_strings(gens)
    for start in range(2**n):
        psi = np.zeros(2**n, dtype=CDTYPE)
        psi[start] = 1
        for j in range(n):
            psi = 0.5 * (psi + signs[j] * apply_pauli(psi, X[j], Z[j], n))
        nn = np.linalg.norm(psi)
        if nn > 1e-6:
            return psi / nn
    raise ValidationFailure("failed to construct stabilizer state")  # pragma: no cover


# ---------------------------------------------------------------------------
# Graph states
# ---------------------------------------------------------------------------

def adjacency(n: int, edges: Iterable[Sequence[int]]) -> np.ndarray:
    a = np.zeros((n, n), dtype=np.uint8)
    for e in edges:
        u, v = int(e[0]), int(e[1])
        if u == v or not (0 <= u < n and 0 <= v < n):
            raise ValidationFailure(f"invalid edge {tuple(e)} for {n} vertices")
        a[u, v] = a[v, u] = 1
    return a


def edges_from_adjacency(a: np.ndarray) -> list[list[int]]:
    n = a.shape[0]
    return [[i, j] for i in range(n) for j in range(i + 1, n) if a[i, j]]


def graph_generators(a: np.ndarray) -> list[str]:
    n = a.shape[0]
    return [pauli_string(np.eye(n, dtype=np.uint8)[v], a[v]) for v in range(n)]


def cut_rank_entropy(a: np.ndarray, subsystem: Sequence[int]) -> int:
    """Exact entanglement entropy (bits) of a graph state across A|B: rank_GF2(Gamma_AB)."""
    n = a.shape[0]
    s = sorted(set(subsystem))
    b = [q for q in range(n) if q not in s]
    if not s or not b:
        return 0
    return gf2.rank(a[np.ix_(s, b)])


def local_complement(a: np.ndarray, v: int) -> np.ndarray:
    a = a.copy()
    nb = np.nonzero(a[v])[0]
    for i in nb:
        for j in nb:
            if i != j:
                a[i, j] ^= 1
    return a


def tableau_to_graph(X: np.ndarray, Z: np.ndarray) -> tuple[np.ndarray, dict[str, list[int]]]:
    """Return an adjacency matrix of a graph state LC-equivalent to the stabilizer state.

    Also returns the local operations used (qubits that received H, then S), modulo Paulis.
    """
    n = X.shape[0]
    X = X.copy() % 2
    Z = Z.copy() % 2
    _, piv = gf2.rref(X)
    candidates = [q for q in range(n) if q not in piv]
    h_set: list[int] | None = None
    # Hadamards on the non-pivot columns usually suffice; otherwise search small subsets.
    trial_sets = [candidates] + [list(c) for r in range(n + 1) for c in _subsets(range(n), r)]
    for hs in trial_sets:
        X2, Z2 = X.copy(), Z.copy()
        X2[:, hs], Z2[:, hs] = Z[:, hs], X[:, hs]
        if gf2.rank(X2) == n:
            X, Z, h_set = X2, Z2, list(hs)
            break
    if h_set is None:  # pragma: no cover - mathematically impossible for valid tableaux
        raise ValidationFailure("could not bring tableau to graph form")
    inv = gf2.inverse(X)
    theta = gf2.matmul(inv, Z)
    if not np.array_equal(theta, theta.T):
        raise ValidationFailure("tableau does not describe a valid stabilizer state (asymmetric)")
    s_set = [int(i) for i in range(n) if theta[i, i]]
    np.fill_diagonal(theta, 0)
    return theta.astype(np.uint8), {"hadamard": sorted(h_set), "phase": s_set}


def _subsets(items, r):
    from itertools import combinations

    return combinations(list(items), r)


def graph_from_state(psi: np.ndarray, n: int, tol: float = 1e-7) -> tuple[np.ndarray, list[str]] | None:
    gens = stabilizer_generators(psi, n, tol)
    if gens is None:
        return None
    X, Z, _ = tableau_from_strings(gens)
    a, _ = tableau_to_graph(X, Z)
    return a, gens


# ---------------------------------------------------------------------------
# Local-Clifford equivalence of graph states (exact, bounded enumeration)
# ---------------------------------------------------------------------------

LC_MAX_NULLSPACE_DIM = 20


def lc_equivalence(a1: np.ndarray, a2: np.ndarray) -> dict[str, Any]:
    """Decide LC-equivalence of graph states |G1>, |G2> on the same labelled vertices.

    Solves  C + D t1 + t2 A + t2 B t1 = 0 (mod 2)  with A,B,C,D diagonal and
    a_i d_i + b_i c_i = 1 for all i  (Van den Nest et al. 2004).
    Returns {"equivalent": True|False|None, "certificate": {...}, "nullspace_dim": k}.
    ``None`` means the bounded enumeration was not completed.
    """
    n = a1.shape[0]
    if a2.shape != a1.shape:
        return {"equivalent": False, "reason": "different number of qubits", "nullspace_dim": 0}
    t1 = a1.astype(np.int64) % 2
    t2 = a2.astype(np.int64) % 2
    # Unknown vector u = (a_0..a_{n-1}, b_..., c_..., d_...)
    rows = []
    for j in range(n):
        for k in range(n):
            r = np.zeros(4 * n, dtype=np.int64)
            # C_jk term: c_j if j == k
            if j == k:
                r[2 * n + j] ^= 1
            # (D t1)_jk = d_j t1[j,k]
            r[3 * n + j] ^= t1[j, k]
            # (t2 A)_jk = t2[j,k] a_k
            r[k] ^= t2[j, k]
            # (t2 B t1)_jk = sum_m t2[j,m] b_m t1[m,k]
            for m in range(n):
                if t2[j, m] and t1[m, k]:
                    r[n + m] ^= 1
            rows.append(r % 2)
    basis = gf2.nullspace(np.array(rows))
    dim = basis.shape[0]
    if dim > LC_MAX_NULLSPACE_DIM:
        return {"equivalent": None, "reason": f"solution space dimension {dim} exceeds enumeration cap", "nullspace_dim": dim}
    for coeffs in product((0, 1), repeat=dim):
        if dim == 0:
            break
        u = np.zeros(4 * n, dtype=np.int64)
        for coef, vec in zip(coeffs, basis, strict=True):
            if coef:
                u ^= vec.astype(np.int64)
        a, b_, c, d = u[:n], u[n : 2 * n], u[2 * n : 3 * n], u[3 * n :]
        if np.all((a * d + b_ * c) % 2 == 1):
            return {
                "equivalent": True,
                "certificate": {"a": a.tolist(), "b": b_.tolist(), "c": c.tolist(), "d": d.tolist()},
                "nullspace_dim": dim,
            }
    return {"equivalent": False, "nullspace_dim": dim}


# Single-qubit Cliffords realising each element of Sp(2, GF(2)) = SL(2, 2) (mod Paulis).
def _sq_cliffords() -> dict[tuple[int, int, int, int], np.ndarray]:
    h = np.array([[1, 1], [1, -1]], dtype=CDTYPE) / np.sqrt(2)
    s = np.diag([1, 1j]).astype(CDTYPE)
    cands = [np.eye(2, dtype=CDTYPE), h, s, h @ s @ h, s @ h, h @ s]
    X = np.array([[0, 1], [1, 0]], dtype=CDTYPE)
    Zm = np.diag([1, -1]).astype(CDTYPE)
    Y = np.array([[0, -1j], [1j, 0]], dtype=CDTYPE)
    paulis = {(1, 0): X, (0, 1): Zm, (1, 1): Y}

    def bits_of(m: np.ndarray) -> tuple[int, int]:
        for k, p in paulis.items():
            if abs(abs(np.trace(p.conj().T @ m)) / 2 - 1) < 1e-9:
                return k
        raise AssertionError

    table = {}
    for u in cands:
        xi = bits_of(u @ X @ u.conj().T)
        zi = bits_of(u @ Zm @ u.conj().T)
        # columns: image of x-unit and z-unit; matrix [[a, b], [c, d]] maps (x, z) -> (a x + b z, c x + d z)
        table[(xi[0], zi[0], xi[1], zi[1])] = u
    return table


SQ_CLIFFORD_TABLE = _sq_cliffords()


def lc_certificate_unitaries(cert: dict[str, list[int]]) -> list[np.ndarray]:
    """Single-qubit Clifford unitaries realising an LC certificate (up to local Paulis)."""
    out = []
    for a, b, c, d in zip(cert["a"], cert["b"], cert["c"], cert["d"], strict=True):
        out.append(SQ_CLIFFORD_TABLE[(int(a), int(b), int(c), int(d))])
    return out


# ---------------------------------------------------------------------------
# LC orbits and LC + isomorphism classes (small n)
# ---------------------------------------------------------------------------

def _to_nx(a: np.ndarray) -> nx.Graph:
    g = nx.Graph()
    g.add_nodes_from(range(a.shape[0]))
    g.add_edges_from(edges_from_adjacency(a))
    return g


def lc_orbit_up_to_isomorphism(a: np.ndarray, max_size: int = 5000) -> list[nx.Graph]:
    """Graphs reachable by local complementations, deduplicated up to isomorphism."""
    start = _to_nx(a)
    reps: dict[str, list[nx.Graph]] = {}

    def seen(g: nx.Graph) -> bool:
        h = nx.weisfeiler_lehman_graph_hash(g, iterations=3)
        for other in reps.get(h, []):
            if nx.is_isomorphic(g, other):
                return True
        reps.setdefault(h, []).append(g)
        return False

    seen(start)
    queue = [start]
    out = [start]
    while queue and len(out) < max_size:
        g = queue.pop()
        a_g = nx.to_numpy_array(g, nodelist=sorted(g.nodes), dtype=np.uint8)
        for v in range(a_g.shape[0]):
            h = _to_nx(local_complement(a_g, v))
            if not seen(h):
                out.append(h)
                queue.append(h)
    return out


def count_lc_classes_connected(n: int) -> int:
    """Number of LC+graph-isomorphism classes of connected graphs on n <= 7 vertices.

    Uses the NetworkX graph atlas (all graphs up to 7 nodes). Literature values
    (Hein, Eisert, Briegel 2004): n=2..7 -> 1, 1, 2, 4, 11, 26.
    """
    if n > 7:
        raise ValidationFailure("graph atlas only covers n <= 7")
    graphs = [g for g in nx.graph_atlas_g() if g.number_of_nodes() == n and nx.is_connected(g)]
    assigned: list[bool] = [False] * len(graphs)
    hashes = [nx.weisfeiler_lehman_graph_hash(g, iterations=3) for g in graphs]
    classes = 0
    for i, g in enumerate(graphs):
        if assigned[i]:
            continue
        classes += 1
        orbit = lc_orbit_up_to_isomorphism(nx.to_numpy_array(g, dtype=np.uint8))
        for h in orbit:
            hh = nx.weisfeiler_lehman_graph_hash(h, iterations=3)
            for j in range(len(graphs)):
                if not assigned[j] and hashes[j] == hh and nx.is_isomorphic(graphs[j], h):
                    assigned[j] = True
    return classes


def default_tol() -> float:
    return DEFAULT_TOL
