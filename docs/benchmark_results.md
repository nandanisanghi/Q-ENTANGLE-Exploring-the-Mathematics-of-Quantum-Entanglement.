# Q-ENTANGLE benchmark report (v0.1.0)

Summary: {'match': 74, 'mismatch': 0, 'no_baseline': 11} · runtime 8.2s (fast_mode=False)

| group | benchmark | quantity | known baseline | result | abs diff | uncertainty | status | source |
|---|---|---|---|---|---|---|---|---|
| states | Bell \|Phi+> | entanglement entropy | 1 | 1 | 0.00e+00 | 1e-08 | match | analytic |
| states | Bell \|Phi+> | concurrence | 1 | 1 | -5.55e-16 | 1e-08 | match | analytic (Wootters 1998) |
| states | Bell \|Phi+> | negativity | 0.5 | 0.5 | -2.22e-16 | 1e-08 | match | analytic |
| states | Bell \|Phi+> | log negativity | 1 | 1 | -3.33e-16 | 1e-08 | match | analytic |
| states | GHZ_3 | min/max bipartite entropy | 1/1 | 1/1 |  | 0 | match | analytic |
| states | GHZ_3 | geometric measure E_G | 0.5 | 0.5 | -1.11e-16 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | GHZ_3 | max QFI (collective) | 9 | 9 | -1.78e-15 | 1e-06 | match | analytic: Heisenberg limit N^2 |
| states | GHZ_3 | stabilizer Renyi entropy M2 | 0 | 1.281370602e-15 | 1.28e-15 | 1e-09 | match | stabilizer state |
| states | W_3 | single-qubit entropy | 0.9182958341 | 0.9182958341 | -2.22e-16 | 1e-08 | match | analytic h(1/n) |
| states | W_3 | geometric measure E_G | 0.5555555556 | 0.5555555556 | 1.42e-13 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | linear cluster_3 | max \|S - cut-rank\| over all cuts | 0 | 2.220446049e-16 | 2.22e-16 | 1e-08 | match | exact GF(2) cut-rank (Hein et al. 2004) |
| states | GHZ_4 | min/max bipartite entropy | 1/1 | 1/1 |  | 0 | match | analytic |
| states | GHZ_4 | geometric measure E_G | 0.5 | 0.5 | 1.11e-16 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | GHZ_4 | max QFI (collective) | 16 | 16 | -3.55e-15 | 1e-06 | match | analytic: Heisenberg limit N^2 |
| states | GHZ_4 | stabilizer Renyi entropy M2 | 0 | 1.281370602e-15 | 1.28e-15 | 1e-09 | match | stabilizer state |
| states | W_4 | single-qubit entropy | 0.8112781245 | 0.8112781245 | 1.11e-16 | 1e-08 | match | analytic h(1/n) |
| states | W_4 | geometric measure E_G | 0.578125 | 0.578125 | 1.27e-13 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | linear cluster_4 | max \|S - cut-rank\| over all cuts | 0 | 2.220446049e-16 | 2.22e-16 | 1e-08 | match | exact GF(2) cut-rank (Hein et al. 2004) |
| states | GHZ_5 | min/max bipartite entropy | 1/1 | 1/1 |  | 0 | match | analytic |
| states | GHZ_5 | geometric measure E_G | 0.5 | 0.5 | -3.33e-16 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | GHZ_5 | max QFI (collective) | 25 | 25 | -7.11e-15 | 1e-06 | match | analytic: Heisenberg limit N^2 |
| states | GHZ_5 | stabilizer Renyi entropy M2 | 0 | 1.281370602e-15 | 1.28e-15 | 1e-09 | match | stabilizer state |
| states | W_5 | single-qubit entropy | 0.7219280949 | 0.7219280949 | 1.11e-16 | 1e-08 | match | analytic h(1/n) |
| states | W_5 | geometric measure E_G | 0.5904 | 0.5904 | 5.03e-14 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | linear cluster_5 | max \|S - cut-rank\| over all cuts | 0 | 6.661338148e-16 | 6.66e-16 | 1e-08 | match | exact GF(2) cut-rank (Hein et al. 2004) |
| states | GHZ_6 | min/max bipartite entropy | 1/1 | 1/1 |  | 0 | match | analytic |
| states | GHZ_6 | geometric measure E_G | 0.5 | 0.5 | -2.22e-16 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | GHZ_6 | max QFI (collective) | 36 | 36 | -7.11e-15 | 1e-06 | match | analytic: Heisenberg limit N^2 |
| states | GHZ_6 | stabilizer Renyi entropy M2 | 0 | 1.281370602e-15 | 1.28e-15 | 1e-09 | match | stabilizer state |
| states | W_6 | single-qubit entropy | 0.6500224216 | 0.6500224216 | -1.11e-16 | 1e-08 | match | analytic h(1/n) |
| states | W_6 | geometric measure E_G | 0.598122428 | 0.598122428 | 1.12e-13 | 1e-06 | match | analytic (Wei & Goldbart 2003) |
| states | linear cluster_6 | max \|S - cut-rank\| over all cuts | 0 | 1.33226763e-15 | 1.33e-15 | 1e-08 | match | exact GF(2) cut-rank (Hein et al. 2004) |
| states | Dicke D(4,2) | geometric measure E_G | 0.625 | 0.625 | 1.48e-13 | 1e-06 | match | analytic: 1 - C(n,k)(k/n)^k((n-k)/n)^(n-k) |
| states | Dicke D(4,2) | single-qubit entropy | 1 | 1 | -1.11e-16 | 1e-08 | match | analytic |
| states | linear cluster_4 | geometric measure E_G | 0.75 | 0.75 | 2.22e-16 | 1e-06 | match | literature (Markham, Miyake, Virmani 2007) |
| states | AME(5,2) | k-uniformity | 2 | 2 | 0.00e+00 | 0 | match | Helwig et al. 2012 |
| states | GHZ_3 | three-tangle | 1 | 1 | -4.44e-16 | 1e-08 | match | analytic (CKW 2000) |
| states | W_3 | three-tangle | 0 | 0 | 0.00e+00 | 1e-08 | match | analytic (CKW 2000) |
| classification | LC classes of connected graphs, n=2 | number of LC+isomorphism classes | 1 | 1 | 0.00e+00 | 0 | match | Hein, Eisert, Briegel PRA 69, 062311 (2004) |
| classification | LC classes of connected graphs, n=3 | number of LC+isomorphism classes | 1 | 1 | 0.00e+00 | 0 | match | Hein, Eisert, Briegel PRA 69, 062311 (2004) |
| classification | LC classes of connected graphs, n=4 | number of LC+isomorphism classes | 2 | 2 | 0.00e+00 | 0 | match | Hein, Eisert, Briegel PRA 69, 062311 (2004) |
| classification | LC classes of connected graphs, n=5 | number of LC+isomorphism classes | 4 | 4 | 0.00e+00 | 0 | match | Hein, Eisert, Briegel PRA 69, 062311 (2004) |
| classification | LC classes of connected graphs, n=6 | number of LC+isomorphism classes | 11 | 11 | 0.00e+00 | 0 | match | Hein, Eisert, Briegel PRA 69, 062311 (2004) |
| classification | LC classes of connected graphs, n=7 | number of LC+isomorphism classes | 26 | 26 | 0.00e+00 | 0 | match | Hein, Eisert, Briegel PRA 69, 062311 (2004) |
| classification | 3-qubit SLOCC | class of GHZ_3 | GHZ | GHZ |  | 0 | match | Dur, Vidal, Cirac 2000 |
| classification | 3-qubit SLOCC | class of W_3 | W | W |  | 0 | match | Dur, Vidal, Cirac 2000 |
| classification | star graph S_5 | catalogue match | GHZ state | GHZ state |  | 0 | match | star graph is LC-equivalent to GHZ (Hein et al. 2004) |
| classification | 5-cycle graph state | is matched as proven-equivalent to AME(5,2) | yes | yes |  | 0 | match | the 5-cycle graph state is the five-qubit code state |
| verification | Bell phi+ | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | GHZ_3 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | GHZ_4 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | GHZ_5 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | W_3 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | W_4 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | W_5 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | D(4,2) | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | cluster_linear_4 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | AME(5,2) | verification status | no failures | no failures |  | 0 | match | internal consistency |
| verification | hypergraph_3 | verification status | no failures | no failures |  | 0 | match | internal consistency |
| tasks | teleportation with Bell pair | average fidelity | 1 | 1 | -1.11e-16 | 1e-09 | match | Bennett et al. 1993 |
| tasks | assisted teleportation with GHZ_3 (X-basis assistant) | average fidelity | 1 | 1 | -3.33e-16 | 1e-09 | match | Karlsson & Bourennane 1998 (controlled teleportation) |
| tasks | assisted teleportation with W_3 | average fidelity | None | 0.8888888889 |  | 1e-09 | no_baseline | computed here (no literature baseline used) |
| tasks | Bell teleportation, depolarizing p=0.05 on both qubits | average fidelity | 0.95125 | 0.95125 | 1.11e-16 | 1e-09 | match | analytic (Pauli-diagonal channel) |
| tasks | Bell teleportation, depolarizing p=0.1 on both qubits | average fidelity | 0.905 | 0.905 | 2.22e-16 | 1e-09 | match | analytic (Pauli-diagonal channel) |
| tasks | 1D cluster MBQC, 4 measurements | minimum branch fidelity | 1 | 1 | -3.33e-16 | 1e-09 | match | Raussendorf & Briegel 2001 (1D patterns) |
| noise | GHZ_3, local depolarizing p=0.05 | fidelity | None | 0.892125 |  | 1e-12 | no_baseline | computed |
| noise | W_3, local depolarizing p=0.05 | fidelity | None | 0.895984375 |  | 1e-12 | no_baseline | computed |
| noise | cluster_3, local depolarizing p=0.05 | fidelity | None | 0.892125 |  | 1e-12 | no_baseline | computed |
| noise | GHZ_4, local depolarizing p=0.05 | fidelity | None | 0.8590972656 |  | 1e-12 | no_baseline | computed |
| noise | W_4, local depolarizing p=0.05 | fidelity | None | 0.869821875 |  | 1e-12 | no_baseline | computed |
| noise | cluster_4, local depolarizing p=0.05 | fidelity | None | 0.8585332031 |  | 1e-12 | no_baseline | computed |
| noise | GHZ_3, phase flip p=0.1 | fidelity | 0.756 | 0.756 | -5.55e-16 | 1e-12 | match | analytic |
| noise | GHZ_5, phase flip p=0.1 | fidelity | 0.66384 | 0.66384 | -4.44e-16 | 1e-12 | match | analytic |
| preparation | GHZ_3 | native CNOT count | 2 | 2 | 0.00e+00 | 0 | match | standard H + CNOT chain |
| preparation | GHZ_3 | generic synthesis CX count (upper bound) | None | 4 |  | 0 | no_baseline | Qiskit StatePreparation |
| preparation | W_3 | native two-qubit gates (CRY + CNOT) | 4 | 4 | 0.00e+00 | 0 | match | linear amplitude-splitting construction |
| preparation | GHZ_4 | native CNOT count | 3 | 3 | 0.00e+00 | 0 | match | standard H + CNOT chain |
| preparation | GHZ_4 | generic synthesis CX count (upper bound) | None | 11 |  | 0 | no_baseline | Qiskit StatePreparation |
| preparation | W_4 | native two-qubit gates (CRY + CNOT) | 6 | 6 | 0.00e+00 | 0 | match | linear amplitude-splitting construction |
| preparation | GHZ_5 | native CNOT count | 4 | 4 | 0.00e+00 | 0 | match | standard H + CNOT chain |
| preparation | GHZ_5 | generic synthesis CX count (upper bound) | None | 26 |  | 0 | no_baseline | Qiskit StatePreparation |
| preparation | W_5 | native two-qubit gates (CRY + CNOT) | 8 | 8 | 0.00e+00 | 0 | match | linear amplitude-splitting construction |
| preparation | GHZ_6 | native CNOT count | 5 | 5 | 0.00e+00 | 0 | match | standard H + CNOT chain |
| preparation | GHZ_6 | generic synthesis CX count (upper bound) | None | 57 |  | 0 | no_baseline | Qiskit StatePreparation |
| preparation | W_6 | native two-qubit gates (CRY + CNOT) | 10 | 10 | 0.00e+00 | 0 | match | linear amplitude-splitting construction |

## Disclaimers
- Runtimes are classical simulation times and imply nothing about quantum speedup or advantage.
- Geometric-measure values come from local optimisation (upper bounds on E_G).
- Noise rows use idealised i.i.d. channel models.
