"""Generators for multipartite state families.

Every generator returns a :class:`GeneratedState` with the state vector, the exact
construction parameters, a preparation circuit when one is known (otherwise
``None``), structural data (graph edges, hyperedges, stabilizer generators) and,
when the amplitudes are exactly representable, a SymPy-friendly description used
by the verification engine for analytic checks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from math import comb
from typing import Any

import networkx as nx
import numpy as np

from app.core.errors import ValidationFailure
from app.quantum import stabilizer as stab
from app.quantum.core import CDTYPE, as_ket, normalize, random_haar_state
from app.quantum.state_generation.circuits import Circuit, simulate


@dataclass
class GeneratedState:
    vector: np.ndarray
    family: str
    num_qubits: int
    parameters: dict[str, Any]
    method: str
    seed: int | None = None
    circuit: Circuit | None = None
    structure: dict[str, Any] = field(default_factory=dict)
    # exact description for symbolic verification: {"type": "uniform_support", "support": [...]} etc.
    exact: dict[str, Any] | None = None
    name: str | None = None


def _ket_from_support(n: int, support: list[int]) -> np.ndarray:
    v = np.zeros(2**n, dtype=CDTYPE)
    v[support] = 1
    return v / np.sqrt(len(support))


def _check_n(n: int, lo: int = 1) -> None:
    if n < lo:
        raise ValidationFailure(f"this family needs at least {lo} qubits", num_qubits=n)


# ---------------------------------------------------------------------------
# Simple families
# ---------------------------------------------------------------------------

def basis_state(n: int, bitstring: str | None = None) -> GeneratedState:
    _check_n(n)
    bitstring = bitstring or "0" * n
    if len(bitstring) != n or any(c not in "01" for c in bitstring):
        raise ValidationFailure("bitstring must contain n characters from {0,1}")
    idx = int(bitstring, 2)
    v = np.zeros(2**n, dtype=CDTYPE)
    v[idx] = 1
    c = Circuit(n)
    for k, b in enumerate(bitstring):
        if b == "1":
            c.add("x", k)
    return GeneratedState(v, "basis", n, {"bitstring": bitstring}, "analytic", circuit=c,
                          exact={"type": "uniform_support", "support": [idx]}, name=f"|{bitstring}>")


def product_state(n: int, angles: list[list[float]] | None = None, seed: int | None = None) -> GeneratedState:
    """Product of single-qubit states cos(t/2)|0> + e^{i p} sin(t/2)|1>."""
    _check_n(n)
    if angles is None:
        rng = np.random.default_rng(seed)
        angles = [[float(np.arccos(1 - 2 * rng.random())), float(2 * np.pi * rng.random())] for _ in range(n)]
    if len(angles) != n or any(len(a) != 2 for a in angles):
        raise ValidationFailure("angles must be a list of n [theta, phi] pairs")
    c = Circuit(n)
    for k, (t, p) in enumerate(angles):
        c.add("ry", k, params=[t])
        c.add("p", k, params=[p])
    return GeneratedState(simulate(c), "product", n, {"angles": angles}, "circuit", seed=seed, circuit=c, name="product")


def bell_state(which: str = "phi+") -> GeneratedState:
    which = which.lower()
    table = {"phi+": ([0, 3], 1), "phi-": ([0, 3], -1), "psi+": ([1, 2], 1), "psi-": ([1, 2], -1)}
    if which not in table:
        raise ValidationFailure("bell variant must be one of phi+, phi-, psi+, psi-")
    supp, sign = table[which]
    v = np.zeros(4, dtype=CDTYPE)
    v[supp[0]] = 1 / np.sqrt(2)
    v[supp[1]] = sign / np.sqrt(2)
    c = Circuit(2)
    if which.startswith("psi"):
        c.add("x", 1)
    c.add("h", 0).add("cx", 0, 1)
    if sign < 0:
        c.add("z", 0)
    return GeneratedState(v, "bell", 2, {"variant": which}, "analytic", circuit=c,
                          exact={"type": "signed_support", "support": supp, "signs": [1, sign]}, name=f"Bell {which}")


def ghz_state(n: int) -> GeneratedState:
    _check_n(n, 2)
    v = _ket_from_support(n, [0, 2**n - 1])
    c = Circuit(n).add("h", 0)
    for k in range(n - 1):
        c.add("cx", k, k + 1)
    return GeneratedState(v, "ghz", n, {}, "analytic", circuit=c,
                          exact={"type": "uniform_support", "support": [0, 2**n - 1]}, name=f"GHZ_{n}")


def w_state(n: int) -> GeneratedState:
    _check_n(n, 2)
    support = [1 << (n - 1 - k) for k in range(n)]
    v = _ket_from_support(n, support)
    # Linear-depth construction with controlled-RY + CNOT (amplitude splitting).
    c = Circuit(n).add("x", 0)
    for k in range(n - 1):
        p = 1.0 / (n - k)
        theta = 2 * np.arccos(np.sqrt(p))
        c.add("cry", k, k + 1, params=[theta])
        c.add("cx", k + 1, k)
    return GeneratedState(v, "w", n, {}, "analytic", circuit=c,
                          exact={"type": "uniform_support", "support": support}, name=f"W_{n}")


def dicke_state(n: int, k: int) -> GeneratedState:
    _check_n(n, 2)
    if not 0 <= k <= n:
        raise ValidationFailure("Dicke excitation number must satisfy 0 <= k <= n")
    support = [i for i in range(2**n) if bin(i).count("1") == k]
    v = _ket_from_support(n, support)
    return GeneratedState(v, "dicke", n, {"k": k}, "analytic", circuit=None,
                          exact={"type": "uniform_support", "support": support},
                          structure={"symmetric_subspace": True, "binomial": comb(n, k)}, name=f"D({n},{k})")


# ---------------------------------------------------------------------------
# Graph / cluster / hypergraph / stabilizer
# ---------------------------------------------------------------------------

def graph_state(n: int, edges: list[list[int]], family: str = "graph", name: str | None = None) -> GeneratedState:
    _check_n(n)
    a = stab.adjacency(n, edges)
    edges = stab.edges_from_adjacency(a)
    c = Circuit(n)
    for q in range(n):
        c.add("h", q)
    for u, w in edges:
        c.add("cz", u, w)
    v = simulate(c)
    support = list(range(2**n))
    # amplitude of |x> is (-1)^{x^T A_upper x} / sqrt(2^n)
    signs = []
    for x in support:
        b = stab.mask_to_bits(x, n)
        signs.append(int((-1) ** (sum(int(b[u] & b[w]) for u, w in edges) % 2)))
    return GeneratedState(v, family, n, {"edges": edges}, "graph_state", circuit=c,
                          structure={"edges": edges, "stabilizer_generators": stab.graph_generators(a)},
                          exact={"type": "signed_support", "support": support, "signs": signs},
                          name=name or f"graph_{n}")


def cluster_state(n: int, topology: str = "linear") -> GeneratedState:
    _check_n(n, 2)
    if topology == "linear":
        edges = [[k, k + 1] for k in range(n - 1)]
    elif topology == "ring":
        if n < 3:
            raise ValidationFailure("ring cluster needs n >= 3")
        edges = [[k, (k + 1) % n] for k in range(n)]
    else:
        raise ValidationFailure("cluster topology must be 'linear' or 'ring'")
    gs = graph_state(n, edges, family="cluster", name=f"cluster_{topology}_{n}")
    gs.parameters["topology"] = topology
    return gs


def named_graph_edges(n: int, topology: str, seed: int | None = None, p: float = 0.5, degree: int = 3,
                      parts: int | None = None) -> list[list[int]]:
    rng_seed = None if seed is None else int(seed)
    if topology == "path":
        g = nx.path_graph(n)
    elif topology == "cycle":
        g = nx.cycle_graph(n)
    elif topology == "complete":
        g = nx.complete_graph(n)
    elif topology == "star":
        g = nx.star_graph(n - 1)
    elif topology == "bipartite":
        k = parts if parts is not None else n // 2
        g = nx.complete_bipartite_graph(k, n - k)
    elif topology == "random":
        g = nx.gnp_random_graph(n, p, seed=rng_seed)
    elif topology == "regular":
        if (n * degree) % 2 or degree >= n:
            raise ValidationFailure("random regular graph needs n*degree even and degree < n")
        g = nx.random_regular_graph(degree, n, seed=rng_seed)
    elif topology == "wheel":
        g = nx.wheel_graph(n)
    else:
        raise ValidationFailure(f"unknown graph topology '{topology}'")
    return [[int(u), int(v)] for u, v in g.edges()]


def hypergraph_state(n: int, hyperedges: list[list[int]]) -> GeneratedState:
    """|H> = prod_e C^{|e|}Z_e |+>^n (Rossi, Huber, Bruss, Macchiavello 2013)."""
    _check_n(n)
    clean: list[list[int]] = []
    for e in hyperedges:
        e2 = sorted(set(int(q) for q in e))
        if not e2 or any(q < 0 or q >= n for q in e2):
            raise ValidationFailure(f"invalid hyperedge {e}")
        clean.append(e2)
    c = Circuit(n)
    for q in range(n):
        c.add("h", q)
    for e in clean:
        if len(e) == 1:
            c.add("z", e[0])
        elif len(e) == 2:
            c.add("cz", *e)
        else:
            c.add("mcz", *e)
    v = simulate(c)
    signs = []
    for x in range(2**n):
        b = stab.mask_to_bits(x, n)
        signs.append(int((-1) ** (sum(int(all(b[q] for q in e)) for e in clean) % 2)))
    return GeneratedState(v, "hypergraph", n, {"hyperedges": clean}, "hypergraph_state", circuit=c,
                          structure={"hyperedges": clean, "max_edge_order": max((len(e) for e in clean), default=0)},
                          exact={"type": "signed_support", "support": list(range(2**n)), "signs": signs},
                          name=f"hypergraph_{n}")


def stabilizer_state(generators: list[str]) -> GeneratedState:
    v = stab.state_from_generators(generators)
    n = len(stab.parse_pauli(generators[0])[1])
    return GeneratedState(v, "stabilizer", n, {"generators": list(generators)}, "stabilizer_projection",
                          structure={"stabilizer_generators": list(generators)}, name=f"stabilizer_{n}")


def random_clifford_state(n: int, seed: int | None, depth: int | None = None) -> GeneratedState:
    rng = np.random.default_rng(seed)
    depth = depth or max(2 * n, 4)
    c = Circuit(n)
    for _ in range(depth):
        for q in range(n):
            g = rng.choice(["h", "s", "i"])
            if g != "i":
                c.add(str(g), q)
        if n > 1:
            perm = rng.permutation(n)
            for k in range(0, n - 1, 2):
                c.add("cx", int(perm[k]), int(perm[k + 1]))
    v = simulate(c)
    gens = stab.stabilizer_generators(v, n) if n <= stab.MAX_PAULI_SPECTRUM_QUBITS else None
    return GeneratedState(v, "stabilizer", n, {"depth": depth, "construction": "random_clifford"}, "random_clifford_circuit",
                          seed=seed, circuit=c, structure={"stabilizer_generators": gens} if gens else {},
                          name=f"random_stabilizer_{n}")


def random_state(n: int, seed: int | None) -> GeneratedState:
    rng = np.random.default_rng(seed)
    return GeneratedState(random_haar_state(n, rng), "random", n, {"distribution": "haar"}, "haar_random",
                          seed=seed, name=f"haar_{n}")


def parameterized_state(n: int, layers: int = 2, params: list[float] | None = None, seed: int | None = None,
                        entangler: str = "cx", connectivity: str = "linear") -> GeneratedState:
    """Hardware-efficient ansatz: [RY, RZ on every qubit] + entangling layer, repeated."""
    _check_n(n)
    count = 2 * n * layers
    if params is None:
        rng = np.random.default_rng(seed)
        params = list(rng.uniform(0, 2 * np.pi, size=count))
    if len(params) != count:
        raise ValidationFailure(f"ansatz needs {count} parameters, got {len(params)}")
    c = ansatz_circuit(n, layers, params, entangler, connectivity)
    return GeneratedState(simulate(c), "parameterized", n,
                          {"layers": layers, "params": [float(p) for p in params], "entangler": entangler,
                           "connectivity": connectivity}, "parameterized_circuit", seed=seed, circuit=c,
                          name=f"ansatz_{n}x{layers}")


def coupling_pairs(n: int, connectivity: str) -> list[tuple[int, int]]:
    if n < 2:
        return []
    if connectivity == "linear":
        return [(k, k + 1) for k in range(n - 1)]
    if connectivity == "ring":
        return [(k, (k + 1) % n) for k in range(n)] if n > 2 else [(0, 1)]
    if connectivity == "all":
        return list(combinations(range(n), 2))
    raise ValidationFailure("connectivity must be linear, ring or all")


def ansatz_circuit(n: int, layers: int, params: list[float], entangler: str = "cx", connectivity: str = "linear") -> Circuit:
    c = Circuit(n)
    i = 0
    for _ in range(layers):
        for q in range(n):
            c.add("ry", q, params=[params[i]])
            c.add("rz", q, params=[params[i + 1]])
            i += 2
        for u, w in coupling_pairs(n, connectivity):
            c.add(entangler, u, w)
    return c


def custom_vector(amplitudes: list[complex], normalize_input: bool = False, tol: float = 1e-9) -> GeneratedState:
    v = as_ket(amplitudes)
    n = int(np.log2(v.size))
    nn = float(np.vdot(v, v).real)
    if abs(nn - 1) > tol:
        if not normalize_input:
            raise ValidationFailure(f"state is not normalized (sum |a|^2 = {nn:.12g}); set normalize=true to rescale",
                                    norm_squared=nn)
        v = normalize(v)
    return GeneratedState(v, "custom", n, {"normalized_on_input": abs(nn - 1) > tol}, "user_vector", name="custom_vector")


def custom_circuit(circuit: dict[str, Any], max_gates: int | None = None) -> GeneratedState:
    c = Circuit.from_dict(circuit, max_gates=max_gates)
    return GeneratedState(simulate(c), "circuit", c.num_qubits, {"circuit": c.as_dict()}, "user_circuit", circuit=c,
                          name="custom_circuit")


def symmetric_superposition(n: int, coefficients: list[complex]) -> GeneratedState:
    """sum_k c_k |D(n,k)> -- a general permutation-symmetric state."""
    if len(coefficients) != n + 1:
        raise ValidationFailure("need n+1 Dicke coefficients")
    v = np.zeros(2**n, dtype=CDTYPE)
    for k, ck in enumerate(coefficients):
        v += complex(ck) * dicke_state(n, k).vector
    return GeneratedState(normalize(v), "symmetric", n, {"dicke_coefficients": [[complex(c).real, complex(c).imag] for c in coefficients]},
                          "symmetric_subspace", structure={"symmetric_subspace": True}, name=f"symmetric_{n}")


AME_5_EDGES = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0]]  # 5-cycle graph state = AME(5,2) (five-qubit code state)


def generate(family: str, n: int | None = None, params: dict[str, Any] | None = None, seed: int | None = None,
             max_gates: int | None = None) -> GeneratedState:
    """Dispatch on family name. ``params`` holds family-specific options."""
    p = dict(params or {})
    f = family.lower()
    if f in ("basis", "computational"):
        return basis_state(int(n or len(p.get("bitstring", "0"))), p.get("bitstring"))
    if f == "product":
        return product_state(int(n or 1), p.get("angles"), seed)
    if f == "bell":
        return bell_state(p.get("variant", "phi+"))
    if f == "ghz":
        return ghz_state(int(n or 3))
    if f == "w":
        return w_state(int(n or 3))
    if f == "dicke":
        return dicke_state(int(n or 4), int(p.get("k", 1)))
    if f == "cluster":
        return cluster_state(int(n or 4), p.get("topology", "linear"))
    if f == "graph":
        nn = int(n or 4)
        edges = p.get("edges")
        if edges is None:
            edges = named_graph_edges(nn, p.get("topology", "path"), seed, float(p.get("p", 0.5)), int(p.get("degree", 3)))
        return graph_state(nn, edges)
    if f == "ame":
        if int(n or 5) != 5:
            raise ValidationFailure("only AME(5,2) (5-cycle graph state) is built in")
        gs = graph_state(5, AME_5_EDGES, family="ame", name="AME(5,2)")
        return gs
    if f == "hypergraph":
        nn = int(n or 3)
        return hypergraph_state(nn, p.get("hyperedges", [list(range(nn))]))
    if f == "stabilizer":
        if "generators" in p:
            return stabilizer_state(p["generators"])
        return random_clifford_state(int(n or 3), seed, p.get("depth"))
    if f in ("random", "haar"):
        return random_state(int(n or 3), seed)
    if f == "parameterized":
        return parameterized_state(int(n or 3), int(p.get("layers", 2)), p.get("params"), seed,
                                   p.get("entangler", "cx"), p.get("connectivity", "linear"))
    if f == "symmetric":
        return symmetric_superposition(int(n or 3), [complex(*c) if isinstance(c, list) else complex(c) for c in p["coefficients"]])
    if f == "custom":
        amps = [complex(a[0], a[1]) if isinstance(a, list | tuple) else complex(a) for a in p["amplitudes"]]
        return custom_vector(amps, bool(p.get("normalize", False)))
    if f == "circuit":
        return custom_circuit(p["circuit"], max_gates=max_gates)
    raise ValidationFailure(f"unknown state family '{family}'", supported=FAMILIES)


FAMILIES = ["basis", "product", "bell", "ghz", "w", "dicke", "cluster", "graph", "ame", "hypergraph", "stabilizer",
            "random", "parameterized", "symmetric", "custom", "circuit"]
