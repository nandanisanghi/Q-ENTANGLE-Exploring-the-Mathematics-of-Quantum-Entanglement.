# Research limitations

Q-ENTANGLE is designed to say what it cannot establish. This page collects those limits in one place.

## Computational scope

- **Exponential cost.** Dense simulation needs 16·2ⁿ bytes per state vector and 16·4ⁿ per density matrix. Defaults: vectors ≤ 14 qubits, density matrices ≤ 8 qubits, discovery ≤ 8 qubits, Pauli spectra ≤ 10, QFI ≤ 10, exhaustive symmetry and permutation searches ≤ 7. The MPS simulator handles larger low-entanglement circuits but truncates (the discarded weight is reported).
- **Pure states.** Classification, GME and most multipartite tests assume pure states. Mixed states (from noise) are analysed only with negativity, purity, entropies, fidelity and a fidelity-based GME *witness*. A witness that is not violated does not prove the absence of GME.
- **Classical simulation only.** No quantum hardware is used. Runtimes are classical and imply nothing about quantum speedup.

## Equivalence and classification

- **LU equivalence** for general n is not decided: invariants prove *inequivalence*; optimisation can only show *numerical consistency*. Local optima may also miss an existing equivalence, so the result is then `potentially_equivalent`, not "inequivalent".
- **SLOCC** is complete only for 3 qubits. For n ≥ 4 there are infinitely many SLOCC classes; Q-ENTANGLE checks only necessary conditions (Schmidt ranks per cut). It does not implement the 4-qubit Verstraete families or polynomial-invariant tests.
- **LC equivalence** is exact but bounded: if the GF(2) null space has dimension > 20, the answer is `unknown`. LC-equivalence ≠ LU-equivalence in general (the LU–LC conjecture is false; Ji et al. 2008).
- **Permutation search** is exhaustive only for n ≤ 7 and uses invariant pruning.

## Discovery and novelty

- The reference **catalogue is small** (product, Bell, GHZ, W, Dicke, linear/ring cluster, AME(5,2), CCZ hypergraph). "Inequivalent to the catalogue" is not "new to science". *Potentially unexplored candidate* is the strongest label the software assigns.
- Strategies sample **tiny regions** of state space. Random circuits mostly produce generic (Haar-like) states that are uninteresting but often catalogue-inequivalent; the `distance_from_known` score therefore needs to be weighed against preparation cost and structure.
- The **ranking weights are a modelling choice**. They are exposed and adjustable precisely because no single objective is canonical.
- **Usefulness** is measured only by assisted-teleportation fidelity over qubit pairs; **robustness** only by negativity under one probe channel.

## Numerical precision

- complex128 arithmetic, tolerance 1e-9, separation factor 1e3. Differences between 1e-9 and 1e-6 are treated as not decisive.
- The **geometric measure** is computed by local optimisation and is reported as an *upper bound* on E_G.
- Optimised candidates are polished to ~1e-10 loss. A state that is "k-uniform within tolerance" is a numerical statement unless the verifier upgrades it analytically.

## Experiments

- **Teleportation** assumes perfect Bell measurements and classical communication; noise acts only on the resource, through i.i.d. single-qubit channels. Assisted protocols use fixed single-qubit measurement bases (X/Y/Z), so better multi-qubit assistant measurements may exist.
- **MBQC** is limited to the 1D cluster (one logical qubit, ≤ 10 measurements). Two-qubit gates on 2D clusters are not implemented.
- **Transformations:** majorization is exact only for bipartite splits. Multipartite LOCC convertibility is open in general and is not decided.
- **Preparation cost** from Qiskit generic synthesis is an upper bound, not the optimal circuit depth or gate count.

## Verification

- "Independent" means a separate code path (different algorithm or library), not a separate team or formal proof. Analytic verification exists only where a closed form is available (named families, GF(2) cut-rank). QuTiP and quimb cross-checks run only when installed; on Windows they are optional.

## Engineering

- Docker images, `docker compose` and the GitHub Actions workflow are defined, but none of them has been executed yet: Docker was not available on the development machine, and the workflow runs only once the repository is pushed to GitHub.
- Synchronous endpoints (e.g. full benchmark run, large classifications) block one worker thread. Only discovery runs as a background job.
- There is no authentication or multi-user isolation. The platform is intended for local or trusted-network research use.
