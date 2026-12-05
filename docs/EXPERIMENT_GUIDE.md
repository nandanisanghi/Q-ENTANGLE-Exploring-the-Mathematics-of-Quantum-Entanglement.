# Experiment guide

Worked workflows in the web UI. Each step names the page, and the API equivalent is in [API.md](API.md).

## 1. Generate and inspect a state

1. **State Laboratory:** choose a family (e.g. `w`), the number of qubits and a seed, then press **Generate state**.
2. The inspector shows the nonzero amplitudes, the density matrix (heatmap and 3D surface, n ≤ 6), the preparation circuit, and the validation/provenance record (Σ|α|², dimension, SHA-256 checksum, parameters).
3. **Analyse** opens the state in the Entanglement Explorer.

Custom input: family `custom` takes `[[re, im], …]` amplitudes (enable *Normalise input* if needed); family `circuit` takes circuit JSON.

## 2. Analyse entanglement

1. **Entanglement Explorer:** pick qubits for subsystem A (and optionally B), then press **Analyse subsystem**. Every metric card shows its definition, formula, value, interpretation, method, tolerance and limitations.
2. **All bipartitions:** entropy, Schmidt rank, purity and negativity on every cut, plus a chart against the maximum possible entropy.
3. **Pairwise structure:** concurrence and mutual-information heatmaps.
4. **Multipartite signature:** GME, k-uniformity/AME, tangles, symmetry group, stabilizer data, geometric measure (an upper bound).
5. **Reduced density matrix:** Re/Im heatmaps of ρ_A with validity checks.

*Expected results:* GHZ_n has S = 1 on every cut, τ₃ = 1 (n = 3) and is permutation symmetric. W_3 has S = 0.918 and τ₃ = 0. The 5-ring cluster is AME (k = 2).

## 3. Classify and compare

1. **State Classification → Classify against catalogue:** gives a verdict and novelty status, then a comparison with each catalogue entry (status, strongest relation, SLOCC status, signature distance, evidence).
2. **Compare two states:** runs each relation (equality, LU, LU+permutation, SLOCC, LC) with evidence.

How to read the status:

- `proven_*` results come with an exact certificate or a decisive invariant.
- `numerically_consistent` means optimisation reproduced the target, which is not a proof.
- `potentially_equivalent` and `unknown` are honest "not decided" answers.

*Example:* GHZ_3 vs the 3-qubit linear cluster is `proven_equivalent` under LU up to permutation; GHZ_3 vs W_3 is `proven_inequivalent` (different SLOCC classes).

## 4. Run a discovery search

1. **Discovery Studio:** set qubits (2–8), budget per strategy, seed, depth limits and the robustness probe; select strategies. For **optimization**, choose an objective: `k_uniform` with k, `entropy_profile` / `schmidt_ranks` with JSON targets such as `{"1": 1, "2": 2}`, or `max_entanglement`.
2. **Start discovery.** Progress updates live; **Stop** cancels cleanly.
3. **Candidates table:** accepted candidates by weighted score, with every component score. Rejected candidates keep their reason (non-GME product blocks, or "duplicate of #k (proven_equivalent via …)").
4. **Multi-objective ranking:** move the weight sliders and **Re-rank**. Hover a score to see its definition.
5. Click a candidate to see its full record. There you can **Run independent verification**, add literature references and record a researcher assessment.
6. **Export** JSON or CSV.

Same seed + same configuration = identical candidates (reproducible). Use different seeds for independent samples.

**About novelty.** `potentially_unexplored_candidate` means the state is proven LU+permutation-inequivalent to every catalogue entry with the same n. The catalogue is small (see the Classification page), so this is a pointer for a literature search, not a finding. The UI only lets a researcher mark `researcher_assessed_novel_candidate` after recording references and a mathematical assessment.

## 5. Teleportation

1. **Computational Experiments → Teleportation:** choose a resource state, sender and receiver; optionally set shots (sampling) and local noise.
2. The result shows the average fidelity over the six Pauli eigenstates, the analytic prediction, per-input fidelities against the classical limit 2/3, the Bell-pair reference under the same noise, and resources.
3. **Verify independently** re-simulates branch by branch.

*Expected values:* Bell = 1; GHZ_3 with X-basis assistant = 1; W_3 (0→1) = 8/9 ≈ 0.8889.

## 6. Measurement-based computation

Enter measurement angles (or a target single-qubit unitary as `[[[re,im],[re,im]],[[re,im],[re,im]]]`). The table lists every measurement record with probability, adapted angles, final byproduct and output fidelity. Without noise, all branches should have fidelity 1.

## 7. State transformations

- **majorization:** pick source, target and the qubits of party A. The result says whether a deterministic LOCC conversion exists (Nielsen) and gives the optimal success probability (Vidal).
- **slocc:** obstructions from Schmidt ranks on all cuts; complete for 3 qubits.
- **graph:** vertices, edges and a list of operations such as `[{"op": "lc", "vertex": 1}, {"op": "measure_y", "vertex": 2}]`. Each step is verified against the predicted graph state on every outcome branch.
- **preparation:** check a circuit against a stored target and report a generic synthesis cost (upper bound).

## 8. Noise robustness

**Noise Laboratory:** pick a state (≤ 8 qubits, density-matrix simulation), a channel, a strength range and steps; optionally restrict the noisy qubits, choose the cut, and track the teleportation fidelity of a pair. The summary reports where the GME fidelity witness and NPT-on-all-cuts are lost. Charts show fidelity, purity, entropies and negativities against p.

*Example:* GHZ_3 under local depolarizing noise loses the GME witness at p ≈ 0.3 (with 11 steps over [0, 0.5]).

## 9. Manage results

**Research Repository:** search and filter experiments; tick two or more and **Compare** (metric table, configuration differences, reproducibility flag); **Duplicate** re-runs a configuration; export JSON/CSV (Markdown for benchmarks); delete. The States tab lists the registry with checksums; Discovery runs lists all jobs.

## 10. Verification Center

Verify any stored state. Work through the queue of unverified discovery candidates. Filter reports by result to find failed or partial checks; click a check to see its definition, evidence and limitations.
