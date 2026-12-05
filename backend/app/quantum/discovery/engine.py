"""Discovery engine: generate -> validate -> characterise -> deduplicate -> classify -> rank.

Ranking is multi-objective with **exposed** component scores in [0, 1] and
user-configurable weights; the weighted score is reported alongside all components
(no hidden single number). Candidates that are not equivalent to any catalogue entry
under the implemented tests are labelled ``potentially_unexplored_candidate`` -- never
"novel".
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.core.errors import Cancelled, ValidationFailure
from app.quantum import core, qiskit_bridge
from app.quantum.classification.equivalence import (
    NUM_CONSISTENT,
    PROVEN_EQ,
    classify_against_catalogue,
    compare_states,
)
from app.quantum.discovery.strategies import STRATEGIES
from app.quantum.entanglement import measures as M
from app.quantum.experiments.teleportation import assisted_fully_entangled_fraction
from app.quantum.multipartite import analyzer as A
from app.quantum.noise.channels import apply_noise

DEFAULT_WEIGHTS = {
    "validity": 1.0,
    "entanglement": 1.0,
    "diversity": 1.0,
    "preparation": 1.0,
    "robustness": 1.0,
    "usefulness": 1.0,
    "distance_from_known": 1.0,
}

SCORE_DEFINITIONS = {
    "validity": "1 if normalisation and all numerical checks pass, else 0 (gates every other score).",
    "entanglement": "Mean over cut sizes k of mean_A S(A)/k (normalised bipartite entanglement), in [0, 1].",
    "diversity": "Min signature distance to other accepted candidates of this job, divided by the job maximum.",
    "preparation": "1 / (1 + entangling_gates / n) using the native circuit, or Qiskit's generic-synthesis CX count (upper bound).",
    "robustness": "Retained fraction of the minimum (over cuts) negativity under the probe noise channel.",
    "usefulness": "(F_tel - 2/3) / (1/3), F_tel = best assisted-teleportation fidelity over qubit pairs (clipped to [0, 1]).",
    "distance_from_known": "0 if equivalent to a catalogue state; otherwise d/(1+d) with d the nearest signature distance.",
}


@dataclass
class CandidateRecord:
    index: int
    strategy: str
    accepted: bool
    rejection_reason: str | None
    state: Any  # GeneratedState
    provenance: dict[str, Any]
    signature: dict[str, Any] | None = None
    classification: dict[str, Any] | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)
    weighted_score: float | None = None
    duplicate_of: int | None = None


def _entanglement_score(sig: dict[str, Any]) -> float:
    vals = [v["mean"] / int(k) for k, v in sig["entropy_by_cut_size"].items()]
    return float(np.mean(vals)) if vals else 0.0


def _robustness(psi: np.ndarray, n: int, probe: dict[str, Any]) -> dict[str, Any]:
    if n > 7:
        return {"score": None, "note": "skipped (density matrices limited to 7 qubits in discovery)"}
    rho = core.ket_to_dm(psi)
    noisy = apply_noise(rho, probe["channel"], float(probe["p"]), None, n)
    cuts = core.all_bipartitions(n)
    ideal = min(M.negativity(rho, c, n) for c in cuts)
    after = min(M.negativity(noisy, c, n) for c in cuts)
    return {"score": float(after / ideal) if ideal > 1e-12 else 0.0, "min_negativity_ideal": ideal,
            "min_negativity_noisy": after, "fidelity": core.fidelity_pure_mixed(psi, noisy), "probe": probe}


def _usefulness(psi: np.ndarray, n: int) -> dict[str, Any]:
    if n < 2 or n > 7:
        return {"score": None, "note": "skipped for n outside 2..7"}
    best: tuple[float, dict[str, Any] | None] = (0.0, None)
    for a in range(n):
        for b in range(a + 1, n):
            others = n - 2
            if others <= 2:
                r = assisted_fully_entangled_fraction(psi, n, a, b)
            else:
                r = max((assisted_fully_entangled_fraction(psi, n, a, b, bases=[c] * others) for c in "XYZ"),
                        key=lambda d: d["average_fef"])
            if r["average_teleportation_fidelity"] > best[0]:
                best = (r["average_teleportation_fidelity"], {"pair": [a, b], "bases": r["bases"]})
    return {"score": float(np.clip((best[0] - 2 / 3) / (1 / 3), 0, 1)), "best_teleportation_fidelity": best[0],
            "best_configuration": best[1],
            "note": "assistant bases: exhaustive for <=2 assistants, uniform X/Y/Z otherwise"}


def _preparation(gs: Any, n: int) -> dict[str, Any]:
    if gs.circuit is not None:
        m = gs.circuit.metrics()
        ent = m["entangling_gate_count"]
        return {"score": 1 / (1 + ent / max(n, 1)), "source": "native circuit", **m}
    generic = qiskit_bridge.generic_preparation_cost(gs.vector) if n <= 7 else None
    if generic and "cx_count" in generic:
        return {"score": 1 / (1 + generic["cx_count"] / max(n, 1)), "source": "generic synthesis upper bound", **generic}
    return {"score": None, "source": "unavailable"}


def run_discovery(config: dict[str, Any], on_candidate: Callable[[CandidateRecord], None] | None = None,
                  on_progress: Callable[[float, str], None] | None = None,
                  should_stop: Callable[[], bool] | None = None, tol: float = 1e-9) -> dict[str, Any]:
    n = int(config["num_qubits"])
    if n < 2:
        raise ValidationFailure("discovery needs at least 2 qubits")
    strategies = config.get("strategies") or ["graph"]
    budget = int(config.get("budget", 10))
    seed = int(config.get("seed", 0))
    weights = {**DEFAULT_WEIGHTS, **(config.get("weights") or {})}
    require_gme = bool(config.get("require_gme", True))
    max_depth = int(config.get("max_depth", 6))
    max_prep_depth = config.get("max_preparation_depth")
    probe = config.get("noise_probe") or {"channel": "depolarizing", "p": 0.05}
    strategy_options = config.get("strategy_options") or {}
    started = time.time()
    total = budget * len(strategies)
    done = 0
    accepted: list[CandidateRecord] = []
    rejected: list[CandidateRecord] = []

    def stop() -> bool:
        return bool(should_stop and should_stop())

    for sname in strategies:
        if sname not in STRATEGIES:
            raise ValidationFailure(f"unknown strategy '{sname}'", supported=list(STRATEGIES))
        opts = {**strategy_options.get(sname, {}), "max_depth": max_depth}
        gen = STRATEGIES[sname](n=n, budget=budget, seed=seed, should_stop=stop, **opts)
        for gs, prov in gen:
            if stop():
                raise Cancelled("discovery job cancelled", candidates=len(accepted))
            done += 1
            idx = len(accepted) + len(rejected)
            rec = CandidateRecord(idx, sname, True, None, gs, prov)
            _evaluate(rec, n, accepted, require_gme, max_prep_depth, probe, tol)
            (accepted if rec.accepted else rejected).append(rec)
            if on_candidate:
                on_candidate(rec)
            if on_progress:
                on_progress(min(done / max(total, 1), 0.99), f"{sname}: {done}/{total} evaluated, {len(accepted)} accepted")
        if stop():
            raise Cancelled("discovery job cancelled", candidates=len(accepted))
    _finalise_scores(accepted, weights)
    if on_progress:
        on_progress(1.0, "completed")
    return {
        "num_qubits": n,
        "accepted": len(accepted),
        "rejected": len(rejected),
        "runtime_seconds": time.time() - started,
        "weights": weights,
        "score_definitions": SCORE_DEFINITIONS,
        "ranking": sorted(((r.index, r.weighted_score) for r in accepted), key=lambda t: -(t[1] or 0)),
        "records": accepted + rejected,
    }


def _evaluate(rec: CandidateRecord, n: int, accepted: list[CandidateRecord], require_gme: bool,
              max_prep_depth: int | None, probe: dict[str, Any], tol: float) -> None:
    psi = rec.state.vector
    norm_dev = abs(core.norm_squared(psi) - 1)
    rec.metrics["norm_deviation"] = norm_dev
    if norm_dev > 1e-8 or not np.all(np.isfinite(psi)):
        rec.accepted, rec.rejection_reason = False, f"invalid state (norm deviation {norm_dev:.2e})"
        rec.scores["validity"] = 0.0
        return
    rec.scores["validity"] = 1.0
    if max_prep_depth is not None and rec.state.circuit is not None and rec.state.circuit.depth() > int(max_prep_depth):
        rec.accepted, rec.rejection_reason = False, f"preparation depth {rec.state.circuit.depth()} exceeds limit {max_prep_depth}"
        return
    sig = A.entanglement_signature(psi, n, tol, circuit_metrics=rec.state.circuit.metrics() if rec.state.circuit else None,
                                   include_geometric=n <= 8)
    rec.signature = sig
    if require_gme and not sig["genuinely_multipartite_entangled"]:
        rec.accepted = False
        rec.rejection_reason = f"not genuinely multipartite entangled (product blocks {sig['product_blocks']})"
        return
    if rec.provenance.get("strategy") == "optimization" and not rec.provenance.get("constraint_satisfied", True):
        rec.metrics["constraint_note"] = f"objective not reached (loss {rec.provenance.get('final_loss'):.3g})"
    vec = A.signature_vector(sig)
    rec.metrics["signature_vector"] = vec.tolist()
    # deduplicate against accepted candidates
    for other in accepted:
        ov = np.asarray(other.metrics["signature_vector"])
        if ov.shape == vec.shape and np.linalg.norm(ov - vec) < 1e-6:
            cmp = compare_states(psi, other.state.vector, tol=tol, run_lu_optimization=True)
            if cmp["overall_status"] in (PROVEN_EQ, NUM_CONSISTENT):
                rec.accepted = False
                rec.duplicate_of = other.index
                rec.rejection_reason = (f"duplicate of candidate #{other.index} "
                                        f"({cmp['overall_status']} via {cmp['overall_relation']})")
                return
            rec.metrics.setdefault("possible_duplicates", []).append(
                {"candidate": other.index, "status": cmp["overall_status"]})
    rec.classification = classify_against_catalogue(psi, tol=tol, deep=True)
    rec.metrics["robustness"] = _robustness(psi, n, probe)
    rec.metrics["usefulness"] = _usefulness(psi, n)
    rec.metrics["preparation"] = _preparation(rec.state, n)
    rec.scores["entanglement"] = _entanglement_score(sig)
    rec.scores["robustness"] = rec.metrics["robustness"]["score"]
    rec.scores["usefulness"] = rec.metrics["usefulness"]["score"]
    rec.scores["preparation"] = rec.metrics["preparation"]["score"]
    known = rec.classification["novelty_status"] in ("known", "approximately_known")
    d = rec.classification.get("nearest_signature_distance") or 0.0
    rec.scores["distance_from_known"] = 0.0 if known else float(d / (1 + d))


def _finalise_scores(accepted: list[CandidateRecord], weights: dict[str, float]) -> None:
    vecs = [np.asarray(r.metrics["signature_vector"]) for r in accepted]
    mins = []
    for i, v in enumerate(vecs):
        ds = [np.linalg.norm(v - w) for j, w in enumerate(vecs) if j != i and w.shape == v.shape]
        mins.append(min(ds) if ds else 0.0)
    mx = max(mins) if mins and max(mins) > 0 else 1.0
    for r, m in zip(accepted, mins, strict=True):
        r.scores["diversity"] = float(m / mx) if len(accepted) > 1 else 1.0
        tot = wsum = 0.0
        for k, w in weights.items():
            s = r.scores.get(k)
            if s is None or w <= 0:
                continue
            tot += w * s
            wsum += w
        r.weighted_score = float(tot / wsum) if wsum else None
