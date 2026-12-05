"""Candidate-generation strategies for the discovery engine.

Each strategy is a generator of ``(GeneratedState, provenance)`` pairs. All
randomness flows from an explicit seed so that every candidate is reproducible
from (strategy, seed, index, config).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from itertools import combinations
from typing import Any

import numpy as np
from scipy.optimize import minimize

from app.core.errors import ValidationFailure
from app.quantum import core
from app.quantum.state_generation import families as F
from app.quantum.state_generation.circuits import Circuit, simulate

ROTATIONS = {"rx", "ry", "rz", "p"}
ONE_Q_FIXED = {"h", "x", "y", "z", "s", "t", "sdg", "tdg", "sx"}
TWO_Q = {"cx", "cz", "swap", "cy", "crx", "cry", "crz", "cp"}
DEFAULT_GATES = ["h", "s", "t", "rx", "ry", "rz", "cx", "cz"]


# ---------------------------------------------------------------------------
# Strategy 1: parameterised / random circuit exploration
# ---------------------------------------------------------------------------

def random_circuit(n: int, depth: int, gate_set: list[str], connectivity: str, rng: np.random.Generator,
                   entangling_probability: float = 0.5) -> Circuit:
    one_q = [g for g in gate_set if g in ONE_Q_FIXED or g in ROTATIONS]
    two_q = [g for g in gate_set if g in TWO_Q]
    three_q = [g for g in gate_set if g in ("ccx", "ccz", "toffoli")]
    pairs = F.coupling_pairs(n, connectivity) if n > 1 else []
    c = Circuit(n)
    for _ in range(depth):
        # brickwork layer: a single-qubit gate on every qubit, then entangling gates on disjoint pairs
        for q in range(n):
            if not one_q:
                break
            g = str(rng.choice(one_q))
            c.add(g, q, params=[float(rng.uniform(0, 2 * np.pi))] if g in ROTATIONS else None)
        used: set[int] = set()
        if pairs and two_q:
            for idx in rng.permutation(len(pairs)):
                u, w = pairs[int(idx)]
                if u in used or w in used or rng.random() > entangling_probability:
                    continue
                g = str(rng.choice(two_q))
                if rng.random() < 0.5:
                    u, w = w, u
                c.add(g, u, w, params=[float(rng.uniform(0, 2 * np.pi))] if g in ("crx", "cry", "crz", "cp") else None)
                used |= {u, w}
        if three_q and n >= 3 and rng.random() < 0.3:
            free = [q for q in range(n) if q not in used]
            if len(free) >= 3:
                qs = [int(q) for q in rng.choice(free, 3, replace=False)]
                c.add("ccx" if "ccx" in three_q or "toffoli" in three_q else "ccz", *qs)
                used |= set(qs)
    return c


def circuit_strategy(n: int, budget: int, seed: int, max_depth: int, gate_set: list[str] | None = None,
                     connectivity: str = "linear", min_depth: int = 2, entangling_probability: float = 0.8, **_: Any) -> Iterator[tuple[F.GeneratedState, dict]]:
    gate_set = [g.lower() for g in (gate_set or DEFAULT_GATES)]
    unknown = [g for g in gate_set if g not in ROTATIONS | ONE_Q_FIXED | TWO_Q | {"ccx", "ccz", "toffoli"}]
    if unknown:
        raise ValidationFailure(f"unsupported gates in gate_set: {unknown}")
    for i in range(budget):
        rng = np.random.default_rng([seed, 1, i])
        depth = int(rng.integers(min(min_depth, max_depth), max_depth + 1))
        c = random_circuit(n, depth, gate_set, connectivity, rng, entangling_probability)
        gs = F.GeneratedState(simulate(c), "circuit_exploration", n, {"circuit": c.as_dict(), "sampled_depth": depth},
                              "random_circuit", seed=seed, circuit=c, name=f"circ_{n}q_{i}")
        yield gs, {"strategy": "circuit", "index": i, "seed": [seed, 1, i], "gate_set": gate_set, "connectivity": connectivity}


# ---------------------------------------------------------------------------
# Strategy 2: graph states
# ---------------------------------------------------------------------------

def graph_strategy(n: int, budget: int, seed: int, topologies: list[str] | None = None,
                   user_graphs: list[list[list[int]]] | None = None, p: float = 0.5, degree: int = 3,
                   **_: Any) -> Iterator[tuple[F.GeneratedState, dict]]:
    topologies = topologies or ["path", "cycle", "complete", "star", "bipartite", "wheel", "random", "regular"]
    emitted = 0
    for g in user_graphs or []:
        if emitted >= budget:
            return
        yield F.graph_state(n, g), {"strategy": "graph", "topology": "user", "edges": g}
        emitted += 1
    deterministic = [t for t in topologies if t in ("path", "cycle", "complete", "star", "bipartite", "wheel")]
    stochastic = [t for t in topologies if t in ("random", "regular")]
    for t in deterministic:
        if emitted >= budget:
            return
        if (t == "cycle" and n < 3) or (t == "wheel" and n < 4):
            continue
        edges = F.named_graph_edges(n, t)
        yield F.graph_state(n, edges, name=f"{t}_{n}"), {"strategy": "graph", "topology": t, "edges": edges}
        emitted += 1
    i = 0
    while emitted < budget and stochastic:
        t = stochastic[i % len(stochastic)]
        s = int(np.random.default_rng([seed, 2, i]).integers(0, 2**31))
        i += 1
        try:
            edges = F.named_graph_edges(n, t, seed=s, p=p, degree=min(degree, n - 1))
        except ValidationFailure:
            if i > 4 * budget:
                return
            continue
        if not edges:
            continue
        yield F.graph_state(n, edges, name=f"{t}_{n}_{i}"), {"strategy": "graph", "topology": t, "graph_seed": s, "edges": edges}
        emitted += 1
        if i > 10 * budget:
            return


# ---------------------------------------------------------------------------
# Strategy 3: hypergraph states
# ---------------------------------------------------------------------------

def hypergraph_strategy(n: int, budget: int, seed: int, max_order: int = 3, edge_probability: float = 0.4,
                        **_: Any) -> Iterator[tuple[F.GeneratedState, dict]]:
    if n < 3:
        raise ValidationFailure("hypergraph exploration needs n >= 3")
    max_order = max(3, min(max_order, n))
    all_edges = [list(c) for k in range(2, max_order + 1) for c in combinations(range(n), k)]
    for i in range(budget):
        rng = np.random.default_rng([seed, 3, i])
        chosen = [e for e in all_edges if rng.random() < edge_probability]
        if not any(len(e) >= 3 for e in chosen):
            higher = [e for e in all_edges if len(e) >= 3]
            chosen.append(higher[int(rng.integers(len(higher)))])
        yield F.hypergraph_state(n, chosen), {"strategy": "hypergraph", "index": i, "seed": [seed, 3, i], "hyperedges": chosen}


# ---------------------------------------------------------------------------
# Strategy 4: symmetry-guided
# ---------------------------------------------------------------------------

def symmetry_strategy(n: int, budget: int, seed: int, symmetry: str = "permutation", real: bool = False,
                      **_: Any) -> Iterator[tuple[F.GeneratedState, dict]]:
    for i in range(budget):
        rng = np.random.default_rng([seed, 4, i])
        if symmetry == "permutation":
            c = rng.normal(size=n + 1) + (0 if real else 1j * rng.normal(size=n + 1))
            gs = F.symmetric_superposition(n, list(c))
        elif symmetry in ("cyclic", "reflection", "dihedral"):
            v = core.random_haar_state(n, rng)
            if real:
                v = v.real.astype(complex)
            group = []
            if symmetry in ("cyclic", "dihedral"):
                group += [tuple((q + k) % n for q in range(n)) for k in range(n)]
            if symmetry in ("reflection", "dihedral"):
                base = group or [tuple(range(n))]
                group += [tuple(reversed(g)) for g in base]
                if symmetry == "reflection":
                    group = [tuple(range(n)), tuple(reversed(range(n)))]
            proj = np.sum([core.permute_qubits(v, g, n) for g in group], axis=0)
            if np.linalg.norm(proj) < 1e-8:
                continue
            gs = F.GeneratedState(core.normalize(proj), "symmetric", n, {"symmetry": symmetry, "group_order": len(group)},
                                  "symmetry_projection", seed=seed, structure={"symmetry_group": [list(g) for g in group]},
                                  name=f"{symmetry}_sym_{n}_{i}")
        else:
            raise ValidationFailure("symmetry must be permutation, cyclic, reflection or dihedral")
        yield gs, {"strategy": "symmetry", "symmetry": symmetry, "index": i, "seed": [seed, 4, i]}


# ---------------------------------------------------------------------------
# Strategy 5: constrained optimisation
# ---------------------------------------------------------------------------

def _cuts_for(n: int, max_size: int | None) -> list[tuple[int, ...]]:
    return [c for c in core.all_bipartitions(n) if max_size is None or len(c) <= max_size]


def objective_function(n: int, objective: dict[str, Any]):
    """Build a loss(psi) >= 0 that is zero iff the requested constraints hold."""
    kind = objective.get("type", "k_uniform")
    sym = objective.get("symmetry")
    sym_weight = float(objective.get("symmetry_weight", 1.0))
    if kind == "k_uniform":
        k = int(objective.get("k", n // 2))
        cuts = _cuts_for(n, k)

        def base(psi: np.ndarray) -> float:
            # Tr(rho^2) = sum_ij |rho_ij|^2 for Hermitian rho
            return float(sum(np.sum(np.abs(core.reduced_dm_pure(psi, c, n)) ** 2) - 2.0 ** -len(c) for c in cuts))
        desc = f"sum over cuts |A| <= {k} of (Tr rho_A^2 - 2^-|A|): zero iff the state is {k}-uniform"
    elif kind == "entropy_profile":
        targets = {int(k): float(v) for k, v in objective["targets"].items()}
        cuts = [c for c in core.all_bipartitions(n) if len(c) in targets]

        def base(psi: np.ndarray) -> float:
            tot = 0.0
            for c in cuts:
                lam = core.schmidt_coefficients(psi, c, n) ** 2
                lam = lam[lam > 1e-15]
                tot += (float(-np.sum(lam * np.log2(lam))) - targets[len(c)]) ** 2
            return tot
        desc = f"sum of squared deviations of S(A) from targets per cut size {targets}"
    elif kind == "schmidt_ranks":
        rank_targets = {int(k): int(v) for k, v in objective["targets"].items()}
        cuts = [c for c in core.all_bipartitions(n) if len(c) in rank_targets]

        def base(psi: np.ndarray) -> float:
            tot = 0.0
            for c in cuts:
                s = np.sort(core.schmidt_coefficients(psi, c, n))[::-1]
                r = rank_targets[len(c)]
                tot += float(np.sum(s[r:] ** 2))  # weight beyond the target rank
                tot += float(max(0.0, 1e-2 - s[min(r, s.size) - 1] ** 2))  # keep the r-th coefficient non-zero
            return tot
        desc = f"Schmidt weight beyond target rank per cut size {rank_targets} (+ non-degeneracy guard)"
    elif kind == "max_entanglement":
        cuts = core.all_bipartitions(n)

        def base(psi: np.ndarray) -> float:
            return float(sum((len(c) - _ent(psi, c, n)) / len(c) for c in cuts) / len(cuts))
        desc = "mean normalised entropy deficit over all cuts"
    else:
        raise ValidationFailure(f"unknown objective type '{kind}'")

    perms = []
    if sym == "permutation":
        perms = [tuple(list(range(k)) + [k + 1, k] + list(range(k + 2, n))) for k in range(n - 1)]
    elif sym == "cyclic":
        perms = [tuple((q + 1) % n for q in range(n))]

    def loss(psi: np.ndarray) -> float:
        val = base(psi)
        for p in perms:
            val += sym_weight * (1 - abs(np.vdot(psi, core.permute_qubits(psi, p, n))) ** 2)
        return val

    return loss, desc


def _ent(psi: np.ndarray, c: tuple[int, ...], n: int) -> float:
    lam = core.schmidt_coefficients(psi, c, n) ** 2
    lam = lam[lam > 1e-15]
    return float(-np.sum(lam * np.log2(lam)))


def optimization_strategy(n: int, budget: int, seed: int, objective: dict[str, Any] | None = None, layers: int = 3,
                          connectivity: str = "all", method: str = "lbfgs", max_iterations: int = 300,
                          entangler: str = "cz", should_stop=None, **_: Any) -> Iterator[tuple[F.GeneratedState, dict]]:
    objective = objective or {"type": "k_uniform", "k": n // 2}
    loss_fn, desc = objective_function(n, objective)
    npar = 2 * n * layers

    def f(x: np.ndarray) -> float:
        return loss_fn(simulate(F.ansatz_circuit(n, layers, list(x), entangler, connectivity)))

    for i in range(budget):
        if should_stop and should_stop():
            return
        rng = np.random.default_rng([seed, 5, i])
        x0 = rng.uniform(0, 2 * np.pi, npar)
        if method == "lbfgs":
            res = minimize(f, x0, method="L-BFGS-B", options={"maxiter": max_iterations, "ftol": 1e-16, "gtol": 1e-12})
            x, val, nfev = res.x, float(res.fun), int(res.nfev)
        elif method == "evolutionary":
            x, val, nfev = _evolution_strategy(f, x0, rng, max_iterations)
        else:
            raise ValidationFailure("optimisation method must be 'lbfgs' or 'evolutionary'")
        if val < 1e-4:  # polish near-feasible solutions so invariants are resolved to high precision
            res2 = minimize(f, x, method="BFGS", options={"gtol": 1e-13, "maxiter": 200})
            if res2.fun < val:
                x, val, nfev = res2.x, float(res2.fun), nfev + int(res2.nfev)
        c = F.ansatz_circuit(n, layers, list(x), entangler, connectivity)
        gs = F.GeneratedState(simulate(c), "optimized", n,
                              {"objective": objective, "layers": layers, "params": [float(v) for v in x],
                               "entangler": entangler, "connectivity": connectivity},
                              f"constrained_optimization_{method}", seed=seed, circuit=c, name=f"opt_{n}q_{i}")
        yield gs, {"strategy": "optimization", "index": i, "seed": [seed, 5, i], "objective": objective,
                   "objective_description": desc, "final_loss": val, "function_evaluations": nfev, "method": method,
                   "constraint_satisfied": val < 1e-6}


def _evolution_strategy(f, x0: np.ndarray, rng: np.random.Generator, iterations: int, pop: int = 16, sigma: float = 0.6):
    best_x, best_v = x0.copy(), f(x0)
    nfev = 1
    for _ in range(max(1, iterations // pop)):
        cands = best_x + sigma * rng.normal(size=(pop, x0.size))
        vals = np.array([f(c) for c in cands])
        nfev += pop
        j = int(np.argmin(vals))
        if vals[j] < best_v:
            best_x, best_v = cands[j], float(vals[j])
            sigma *= 1.1
        else:
            sigma *= 0.85
        if best_v < 1e-10 or sigma < 1e-6:
            break
    return best_x, best_v, nfev


STRATEGIES: dict[str, Callable[..., Iterator[tuple[F.GeneratedState, dict]]]] = {
    "circuit": circuit_strategy,
    "graph": graph_strategy,
    "hypergraph": hypergraph_strategy,
    "symmetry": symmetry_strategy,
    "optimization": optimization_strategy,
}
