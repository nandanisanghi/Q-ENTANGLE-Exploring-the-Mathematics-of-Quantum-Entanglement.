# Development roadmap

Prioritised next steps. Each item says why it matters scientifically or operationally.

## Near term

1. **Larger reference catalogue.** Add 4-qubit Verstraete SLOCC families, the |L⟩ / |M⟩ / |χ⟩ / HS states, 3-uniform 6-qubit states, and AME(6,3) graph states. This is the single biggest lever for making "potentially unexplored" meaningful.
2. **Polynomial SLOCC invariants for 4 qubits** (hyperdeterminant, the H, L, M, D invariants) to decide more `unknown` SLOCC results.
3. **Mixed-state GME tools:** biseparability SDPs (PPT-mixer, Jungnitsch et al. 2011) via an optional CVXPY backend.
4. **Background jobs for all long tasks** (benchmarks, large classifications) using the existing JobManager, with progress in the UI.
5. **Authentication and per-user workspaces** for shared deployments.

## Medium term

6. **2D cluster MBQC** with gate patterns (CNOT, arbitrary rotations) and flow / gflow determinism checks.
7. **Optimal state preparation:** depth-optimal search for small n (SAT / A* over Clifford+T or native gate sets) to replace generic upper bounds.
8. **Tensor-network discovery** for 10–30 qubits: MPS/PEPS-restricted searches for k-uniform-like structure with bounded bond dimension.
9. **Device-aware noise:** correlated noise, crosstalk and coherent errors, with import of device calibration data. Results would still be labelled as models.
10. **Literature integration:** arXiv/DOI metadata lookup when adding references, and export of a candidate dossier (state, invariants, evidence, references) for peer review.

## Long term

11. **Formal certificates:** export LC/permutation certificates and GF(2) solutions in a machine-checkable format, and connect to a proof assistant for invariant arguments.
12. **Qudit support** (d > 2), including AME states such as AME(4,3).
13. **Hardware execution (optional plugin):** run preparation circuits and fidelity witnesses on real devices, kept strictly separate from the exact-simulation core and labelled as experimental data.

## Engineering backlog

- Split the Plotly bundle further or switch the 3D view to a lighter renderer (the lazy chunk is ~4.7 MB).
- Property-based tests (Hypothesis) for every equivalence relation and invariant.
- Playwright end-to-end tests against a live backend in CI.
- OpenTelemetry tracing for long requests.
