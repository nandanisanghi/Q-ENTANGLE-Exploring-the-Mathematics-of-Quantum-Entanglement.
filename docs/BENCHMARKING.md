# Benchmarking

The benchmark suite (`backend/app/quantum/benchmarks/suite.py`) checks that Q-ENTANGLE reproduces **known values**: closed-form results and published numbers. It is a correctness benchmark, not a performance contest. Runtimes are reported only so users can plan experiments. They are classical simulation times and say nothing about quantum advantage.

## Running

```bash
python scripts/run_benchmarks.py           # full suite -> docs/benchmark_results.md, exit 1 on any mismatch
python scripts/run_benchmarks.py --fast    # n ≤ 5 states, skips the n = 7 LC count
python scripts/run_benchmarks.py --json out.json
```

You can also use the **Benchmarks** page (stored as an experiment and exportable as Markdown) or `POST /api/benchmarks/run`. CI runs the fast suite on every push.

## Row format

Each row records `group, benchmark, quantity, known_baseline, result, absolute_difference, relative_difference, uncertainty, status, baseline_source, limitations`.

- `match`: |result − baseline| ≤ uncertainty (numeric), or exact equality (categorical).
- `mismatch`: the reproduction failed. The script exits non-zero.
- `no_baseline`: a computed value with no independent literature or analytic baseline in the suite (e.g. noisy fidelities, generic-synthesis CX counts). It is reported for transparency and is **not** counted as validated.

## Groups

| Group | What is checked | Baselines |
|---|---|---|
| states | Bell entropy, concurrence and negativity; GHZ_n entropies, E_G = 1/2, QFI = n², M₂ = 0; W_n single-qubit entropy h(1/n) and E_G = 1 − ((n−1)/n)^{n−1}; cluster entropy = GF(2) cut-rank on all cuts; D(4,2) E_G = 0.625; cluster_4 E_G = 0.75; AME(5,2) is 2-uniform; τ₃(GHZ) = 1, τ₃(W) = 0 | analytic; Wei & Goldbart 2003; Markham et al. 2007; Helwig et al. 2012; CKW 2000 |
| classification | Number of LC classes of connected graphs up to isomorphism for n = 2…7 (1, 1, 2, 4, 11, 26); 3-qubit SLOCC classes of GHZ and W; star graph ≅ GHZ; 5-cycle ≅ AME(5,2) | Hein, Eisert, Briegel 2004; Dür, Vidal, Cirac 2000 |
| verification | The independent verifier reports no failures on Bell, GHZ_3…5, W_3…5, D(4,2), cluster_4, AME(5,2), hypergraph_3 | internal consistency between independent code paths |
| tasks | Bell teleportation F = 1; GHZ_3 assisted teleportation F = 1; Bell teleportation with depolarizing p = 0.05 / 0.1 on both qubits (F = 0.95125 / 0.905); 4-step MBQC with all branches exact | Bennett 1993; Karlsson & Bourennane 1998; analytic Pauli-channel formula; Raussendorf & Briegel 2001 |
| noise | GHZ_3 and GHZ_5 fidelity under phase flip p = 0.1 (0.756, 0.66384), plus computed depolarizing fidelities | analytic |
| preparation | Native CNOT counts of GHZ_n (n−1) and two-qubit gate counts of the W_n construction (2(n−1)); Qiskit generic-synthesis CX counts as upper bounds | standard constructions |

## Latest results

Full mode, v0.1.0: **74 match, 0 mismatch, 11 without baseline**, runtime ≈ 8–15 s on a laptop CPU. The complete table is in [benchmark_results.md](benchmark_results.md).

## Adding a benchmark

Add a `_row(group, name, quantity, baseline, result, tolerance, source, limitations)` call in the relevant group function of `suite.py`. Every baseline needs a source: a citation, or a derivation that states "analytic". Do not add baselines computed by Q-ENTANGLE itself; such values belong in `no_baseline` rows.
