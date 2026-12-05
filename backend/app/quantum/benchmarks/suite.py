"""Scientific benchmark suite: known reference states with known (analytic or literature) values.

Every row distinguishes the known baseline, the computed result, absolute and
relative difference, the numerical uncertainty (tolerance) and limitations.
No runtime-based "speedup" claims are made.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from math import comb, log2
from typing import Any

import numpy as np

from app import __version__
from app.quantum import core
from app.quantum import stabilizer as stab
from app.quantum.classification.equivalence import classify_against_catalogue, three_qubit_slocc_class
from app.quantum.entanglement import measures as M
from app.quantum.experiments import mbqc as MB
from app.quantum.experiments import teleportation as T
from app.quantum.multipartite import analyzer as A
from app.quantum.noise.channels import apply_noise
from app.quantum.state_generation import families as F
from app.quantum.verification.verifier import verify_state


def h2(p: float) -> float:
    return 0.0 if p in (0, 1) else -p * log2(p) - (1 - p) * log2(1 - p)


Row = dict[str, Any]


def _row(group: str, name: str, quantity: str, baseline: float | str | None, result: float | str, tol: float,
         source: str, limitations: str = "") -> Row:
    status = "no_baseline"
    absd = reld = None
    if isinstance(baseline, (int, float)) and isinstance(result, (int, float)):
        absd = float(result - baseline)
        reld = float(absd / baseline) if baseline != 0 else None
        status = "match" if abs(absd) <= tol else "mismatch"
    elif baseline is not None:
        status = "match" if str(baseline) == str(result) else "mismatch"
    return {"group": group, "benchmark": name, "quantity": quantity, "known_baseline": baseline, "result": result,
            "absolute_difference": absd, "relative_difference": reld, "uncertainty": tol, "status": status,
            "baseline_source": source, "limitations": limitations}


def _sig(gs: F.GeneratedState) -> dict[str, Any]:
    return A.entanglement_signature(gs.vector, gs.num_qubits)


def state_benchmarks(max_n: int = 6) -> list[Row]:
    rows: list[Row] = []
    tol = 1e-8
    b = F.bell_state().vector
    rho = core.ket_to_dm(b)
    rows += [
        _row("states", "Bell |Phi+>", "entanglement entropy", 1.0, M.von_neumann_entropy(core.reduced_dm_pure(b, [0], 2)), tol, "analytic"),
        _row("states", "Bell |Phi+>", "concurrence", 1.0, M.concurrence(rho), tol, "analytic (Wootters 1998)"),
        _row("states", "Bell |Phi+>", "negativity", 0.5, M.negativity(rho, [0], 2), tol, "analytic"),
        _row("states", "Bell |Phi+>", "log negativity", 1.0, M.log_negativity(rho, [0], 2), tol, "analytic"),
    ]
    for n in range(3, max_n + 1):
        g = F.ghz_state(n)
        s = _sig(g)
        rows.append(_row("states", f"GHZ_{n}", "min/max bipartite entropy", "1/1",
                         f"{min(p['entropy'] for p in s['bipartitions']):.0f}/{max(p['entropy'] for p in s['bipartitions']):.0f}", 0, "analytic"))
        rows.append(_row("states", f"GHZ_{n}", "geometric measure E_G", 0.5, s["geometric_measure"]["value"], 1e-6,
                         "analytic (Wei & Goldbart 2003)", "numerical optimisation (upper bound)"))
        rows.append(_row("states", f"GHZ_{n}", "max QFI (collective)", float(n * n), M.qfi_metric(g.vector).value, 1e-6,
                         "analytic: Heisenberg limit N^2"))
        rows.append(_row("states", f"GHZ_{n}", "stabilizer Renyi entropy M2", 0.0, s["stabilizer"]["stabilizer_renyi_entropy_M2"], 1e-9, "stabilizer state"))
        w = F.w_state(n)
        sw = _sig(w)
        rows.append(_row("states", f"W_{n}", "single-qubit entropy", h2(1 / n),
                         [p["entropy"] for p in sw["bipartitions"] if len(p["subsystem"]) == 1][0], tol, "analytic h(1/n)"))
        rows.append(_row("states", f"W_{n}", "geometric measure E_G", 1 - ((n - 1) / n) ** (n - 1), sw["geometric_measure"]["value"], 1e-6,
                         "analytic (Wei & Goldbart 2003)", "numerical optimisation (upper bound)"))
        c = F.cluster_state(n)
        a = stab.adjacency(n, c.parameters["edges"])
        sc = _sig(c)
        worst = max(abs(p["entropy"] - stab.cut_rank_entropy(a, p["subsystem"])) for p in sc["bipartitions"])
        rows.append(_row("states", f"linear cluster_{n}", "max |S - cut-rank| over all cuts", 0.0, worst, tol, "exact GF(2) cut-rank (Hein et al. 2004)"))
    d = F.dicke_state(4, 2)
    sd = _sig(d)
    max_ov = comb(4, 2) * 0.5**4
    rows.append(_row("states", "Dicke D(4,2)", "geometric measure E_G", 1 - max_ov, sd["geometric_measure"]["value"], 1e-6,
                     "analytic: 1 - C(n,k)(k/n)^k((n-k)/n)^(n-k)", "numerical optimisation (upper bound)"))
    rows.append(_row("states", "Dicke D(4,2)", "single-qubit entropy", 1.0,
                     [p["entropy"] for p in sd["bipartitions"] if len(p["subsystem"]) == 1][0], tol, "analytic"))
    cl4 = _sig(F.cluster_state(4))
    rows.append(_row("states", "linear cluster_4", "geometric measure E_G", 0.75, cl4["geometric_measure"]["value"], 1e-6,
                     "literature (Markham, Miyake, Virmani 2007)", "numerical optimisation (upper bound)"))
    ame = _sig(F.generate("ame", 5))
    rows.append(_row("states", "AME(5,2)", "k-uniformity", 2, ame["k_uniformity"], 0, "Helwig et al. 2012"))
    rows.append(_row("states", "GHZ_3", "three-tangle", 1.0, A.three_tangle(F.ghz_state(3).vector), tol, "analytic (CKW 2000)"))
    rows.append(_row("states", "W_3", "three-tangle", 0.0, A.three_tangle(F.w_state(3).vector), tol, "analytic (CKW 2000)"))
    return rows


def classification_benchmarks(include_n7: bool = False) -> list[Row]:
    rows: list[Row] = []
    lit = {2: 1, 3: 1, 4: 2, 5: 4, 6: 11, 7: 26}
    for n in range(2, 8 if include_n7 else 7):
        t = time.time()
        rows.append(_row("classification", f"LC classes of connected graphs, n={n}", "number of LC+isomorphism classes", lit[n],
                         stab.count_lc_classes_connected(n), 0, "Hein, Eisert, Briegel PRA 69, 062311 (2004)",
                         f"runtime {time.time() - t:.2f}s (not a performance claim)"))
    rows.append(_row("classification", "3-qubit SLOCC", "class of GHZ_3", "GHZ", three_qubit_slocc_class(F.ghz_state(3).vector, 1e-9), 0, "Dur, Vidal, Cirac 2000"))
    rows.append(_row("classification", "3-qubit SLOCC", "class of W_3", "W", three_qubit_slocc_class(F.w_state(3).vector, 1e-9), 0, "Dur, Vidal, Cirac 2000"))
    star = classify_against_catalogue(F.graph_state(5, [[0, k] for k in range(1, 5)]).vector)
    rows.append(_row("classification", "star graph S_5", "catalogue match", "GHZ state", star["comparisons"][0]["name"], 0,
                     "star graph is LC-equivalent to GHZ (Hein et al. 2004)"))
    ring = classify_against_catalogue(F.cluster_state(5, "ring").vector)
    rows.append(_row("classification", "5-cycle graph state", "is matched as proven-equivalent to AME(5,2)",
                     "yes", "yes" if any(c["reference"] == "ame_5_2" and c["status"] == "proven_equivalent" for c in ring["comparisons"]) else "no",
                     0, "the 5-cycle graph state is the five-qubit code state"))
    return rows


def verification_benchmarks(max_n: int = 5) -> list[Row]:
    rows = []
    for gs in [F.bell_state(), *[F.ghz_state(n) for n in range(3, max_n + 1)], *[F.w_state(n) for n in range(3, max_n + 1)],
               F.dicke_state(4, 2), F.cluster_state(4), F.generate("ame", 5), F.hypergraph_state(3, [[0, 1, 2]])]:
        rep = verify_state(gs.vector, gs.num_qubits, circuit=gs.circuit, exact=gs.exact, structure=gs.structure)
        rows.append(_row("verification", gs.name or gs.family, "verification status", "no failures",
                         "no failures" if rep["overall"] != "failed_verification" else "FAILED", 0, "internal consistency",
                         f"overall={rep['overall']}, checks={len(rep['checks'])}"))
    return rows


def task_benchmarks() -> list[Row]:
    rows = []
    r = T.simulate_teleportation(F.bell_state().vector, 2, 0, 1)
    rows.append(_row("tasks", "teleportation with Bell pair", "average fidelity", 1.0, r["average_fidelity"], 1e-9, "Bennett et al. 1993"))
    r = T.simulate_teleportation(F.ghz_state(3).vector, 3, 0, 2)
    rows.append(_row("tasks", "assisted teleportation with GHZ_3 (X-basis assistant)", "average fidelity", 1.0, r["average_fidelity"], 1e-9,
                     "Karlsson & Bourennane 1998 (controlled teleportation)"))
    r = T.simulate_teleportation(F.w_state(3).vector, 3, 0, 2)
    rows.append(_row("tasks", "assisted teleportation with W_3", "average fidelity", None, r["average_fidelity"], 1e-9,
                     "computed here (no literature baseline used)", "optimal over X/Y/Z assistant bases only"))
    for p in (0.05, 0.1):
        r = T.simulate_teleportation(F.bell_state().vector, 2, 0, 1, noise={"channel": "depolarizing", "p": p})
        # local depolarizing on both qubits: Bell fidelity (1-p)^2 + p(2-p)/4 -> F_avg = (2F+1)/3
        fe = (1 - p) ** 2 + (1 - (1 - p) ** 2) / 4
        rows.append(_row("tasks", f"Bell teleportation, depolarizing p={p} on both qubits", "average fidelity",
                         (2 * fe + 1) / 3, r["average_fidelity"], 1e-9, "analytic (Pauli-diagonal channel)"))
    m = MB.run_1d_pattern([0.4, 1.3, -0.2, 2.1])
    rows.append(_row("tasks", "1D cluster MBQC, 4 measurements", "minimum branch fidelity", 1.0, m["minimum_branch_fidelity"], 1e-9,
                     "Raussendorf & Briegel 2001 (1D patterns)"))
    return rows


def noise_benchmarks() -> list[Row]:
    rows = []
    for n in (3, 4):
        for name, gs in (("GHZ", F.ghz_state(n)), ("W", F.w_state(n)), ("cluster", F.cluster_state(n))):
            rho = apply_noise(core.ket_to_dm(gs.vector), "depolarizing", 0.05, None, n)
            rows.append(_row("noise", f"{name}_{n}, local depolarizing p=0.05", "fidelity", None,
                             core.fidelity_pure_mixed(gs.vector, rho), 1e-12, "computed", "model noise, not a device"))
    # analytic check: GHZ_n under local dephasing p: F = (1 + (1-2p)^n)/2
    for n in (3, 5):
        p = 0.1
        rho = apply_noise(core.ket_to_dm(F.ghz_state(n).vector), "phase_flip", p, None, n)
        rows.append(_row("noise", f"GHZ_{n}, phase flip p={p}", "fidelity", (1 + (1 - 2 * p) ** n) / 2,
                         core.fidelity_pure_mixed(F.ghz_state(n).vector, rho), 1e-12, "analytic"))
    return rows


def preparation_benchmarks(max_n: int = 6) -> list[Row]:
    from app.quantum import qiskit_bridge

    rows = []
    for n in range(3, max_n + 1):
        g = F.ghz_state(n)
        m = g.circuit.metrics()  # type: ignore[union-attr]
        rows.append(_row("preparation", f"GHZ_{n}", "native CNOT count", n - 1, m["entangling_gate_count"], 0, "standard H + CNOT chain"))
        gen = qiskit_bridge.generic_preparation_cost(g.vector)
        if gen and "cx_count" in gen:
            rows.append(_row("preparation", f"GHZ_{n}", "generic synthesis CX count (upper bound)", None, gen["cx_count"], 0,
                             "Qiskit StatePreparation", "illustrates the gap between structured and generic preparation"))
        w = F.w_state(n)
        rows.append(_row("preparation", f"W_{n}", "native two-qubit gates (CRY + CNOT)", 2 * (n - 1),
                         w.circuit.metrics()["entangling_gate_count"], 0, "linear amplitude-splitting construction"))  # type: ignore[union-attr]
    return rows


def run_all(fast: bool = True) -> dict[str, Any]:
    t = time.time()
    groups: dict[str, Callable[[], list[Row]]] = {
        "states": lambda: state_benchmarks(5 if fast else 6),
        "classification": lambda: classification_benchmarks(include_n7=not fast),
        "verification": lambda: verification_benchmarks(4 if fast else 5),
        "tasks": task_benchmarks,
        "noise": noise_benchmarks,
        "preparation": lambda: preparation_benchmarks(5 if fast else 6),
    }
    rows: list[Row] = []
    for _, fn in groups.items():
        rows += fn()
    summary = {s: sum(1 for r in rows if r["status"] == s) for s in ("match", "mismatch", "no_baseline")}
    return {
        "software_version": __version__,
        "runtime_seconds": time.time() - t,
        "fast_mode": fast,
        "summary": summary,
        "rows": rows,
        "disclaimers": [
            "Runtimes are classical simulation times and imply nothing about quantum speedup or advantage.",
            "Geometric-measure values come from local optimisation (upper bounds on E_G).",
            "Noise rows use idealised i.i.d. channel models.",
        ],
    }


def to_markdown(report: dict[str, Any]) -> str:
    lines = [f"# Q-ENTANGLE benchmark report (v{report['software_version']})", "",
             f"Summary: {report['summary']} · runtime {report['runtime_seconds']:.1f}s (fast_mode={report['fast_mode']})", "",
             "| group | benchmark | quantity | known baseline | result | abs diff | uncertainty | status | source |",
             "|---|---|---|---|---|---|---|---|---|"]
    def cell(v: Any) -> str:
        return str(v).replace("|", r"\|")

    for r in report["rows"]:
        res = f"{r['result']:.10g}" if isinstance(r["result"], float) else str(r["result"])
        base = f"{r['known_baseline']:.10g}" if isinstance(r["known_baseline"], float) else str(r["known_baseline"])
        ad = "" if r["absolute_difference"] is None else f"{r['absolute_difference']:.2e}"
        lines.append("| " + " | ".join(cell(v) for v in (r["group"], r["benchmark"], r["quantity"], base, res, ad, r["uncertainty"], r["status"], r["baseline_source"])) + " |")
    lines += ["", "## Disclaimers", *[f"- {d}" for d in report["disclaimers"]]]
    return "\n".join(lines) + "\n"


__all__ = ["run_all", "to_markdown", "np"]
