# Mathematical methods

How each quantity is computed, with the numerical safeguards used. Defaults are tolerance `ε = 1e-9` and separation factor `s = 1e3`.

## Linear-algebra primitives (`quantum/core.py`)

| Operation | Method |
|---|---|
| Reduced state of a pure state | Permute qubits so A comes first, reshape ψ to a 2^{\|A\|}×2^{\|B\|} matrix M; ρ_A = M M†. |
| Reduced state of a mixed state | Reshape ρ to a rank-2n tensor and contract traced indices with `einsum`. |
| Schmidt coefficients | Singular values of M (LAPACK `gesdd`). Squared values are the eigenvalues of ρ_A, so no eigendecomposition is needed for pure states. |
| Partial transpose | Tensor index swap of the A indices. |
| Spectra | `eigvalsh` on Hermitised matrices. Negative eigenvalues with \|λ\| < ε are clipped to 0; larger negative eigenvalues raise `NumericalError` instead of being hidden. |
| Bipartitions | All A with \|A\| ≤ n/2, and for \|A\| = n/2 only those containing qubit 0 (each unordered cut appears once). |

## Entanglement measures

- **Entropy:** S = −Σ p log₂ p over Schmidt probabilities p > ε.
- **Negativity, pure states:** N = ((Σ s_i)² − 1)/2, exact without forming ρ^{T_A}. **Mixed states:** the trace norm from eigenvalues of ρ^{T_A}.
- **Concurrence:** Wootters' formula. The square roots of eigenvalues of ρ ρ̃ are taken from `eigvals` and clipped at 0.
- **QFI:** pure states use F_{αβ} = 4 Re(⟨½{J_α, J_β}⟩ − ⟨J_α⟩⟨J_β⟩) for the collective spin generators J_x, J_y, J_z. Mixed states use the spectral formula F_{αβ} = 2 Σ_{λ_i+λ_j>ε} (λ_i−λ_j)²/(λ_i+λ_j) Re(⟨i|J_α|j⟩⟨j|J_β|i⟩). The reported value is the largest eigenvalue of the 3×3 matrix (the optimal collective direction). Limited to n ≤ 10.

## Multipartite quantities (`quantum/multipartite/analyzer.py`)

- **GME (pure):** min over cuts of S(ρ_A) > ε.
- **Product factorisation:** recursive search for the finest partition: a block splits off whenever some subset has S(A) = 0 (within ε). Exponential in n, bounded by the qubit limit.
- **k-uniformity:** largest k such that every k-qubit marginal has all eigenvalues 2^{−k} within ε. AME iff k = ⌊n/2⌋.
- **Three-tangle:** Cayley hyperdeterminant formula τ₃ = 4|d₁ − 2d₂ + 4d₃| in the computational basis (n = 3 only).
- **n-tangle:** |ψᵀ σ_y^{⊗n} ψ|² for even n.
- **Geometric measure:** alternating maximisation. Each single-qubit factor is updated to the normalised contraction of ψ with all other factors (an exact local optimum per step). There are 8 random restarts with up to 200 sweeps each. Because the search is local, **the result is an upper bound on E_G**, and the UI says so. It reproduces the analytic values for GHZ, W, Dicke and cluster states to 1e-13 (see the benchmarks).
- **Symmetry:** full permutation symmetry is tested with the n−1 adjacent transpositions (they generate S_n); cyclic translation and reflection are tested directly. For n ≤ 7 the full group {σ : |⟨ψ|P_σψ⟩| = 1 within 1e-8} is enumerated exhaustively; above that the exhaustive search is skipped and the UI says so.
- **MPS bond dimensions:** Schmidt ranks of the contiguous cuts {0..k}|{k+1..n−1}.

## Stabilizer formalism (`quantum/stabilizer.py`, `quantum/gf2.py`)

- **Pauli spectrum:** all 4ⁿ expectation values via a fast Walsh–Hadamard transform over the X-part (O(n·4ⁿ)), limited to n ≤ 10.
- **Stabilizer test:** exactly 2ⁿ Paulis with |⟨P⟩| = 1 (within ε) ⇔ stabilizer state. Generators come from GF(2) row reduction of those Paulis.
- **Stabilizer Rényi entropy:** M₂ = −log₂(Σ_P ⟨P⟩⁴/2ⁿ).
- **Tableau → graph:** Gaussian elimination brings the X-block to full rank; Hadamards are applied where needed, and the remaining Z-block is the adjacency matrix. Single-qubit Clifford corrections are recorded so the LC-equivalent graph is certified.
- **Cut-rank entropy:** rank over GF(2) of Γ[A, B]. This is exact integer arithmetic, used by the verifier as an analytic check.
- **LC-equivalence (Van den Nest–Dehaene–De Moor):** find diagonal A, B, C, D ∈ GF(2)^{n×n} with C + DΓ₁ + Γ₂A + Γ₂BΓ₁ = 0 (mod 2) and a_i d_i + b_i c_i = 1 for every i. The linear part is a homogeneous system in 4n unknowns; its null space is computed over GF(2). Its elements are enumerated (dimension ≤ 20, i.e. ≤ 2²⁰ candidates) and filtered by the quadratic constraint a_i d_i + b_i c_i = 1. A solution is converted into explicit single-qubit Clifford unitaries (`SQ_CLIFFORD_TABLE`), and the certificate is **checked by applying the unitaries to the state vector**. If the enumeration bound is exceeded, the answer is `None` (reported as `unknown`), never a guess.
- **LC-class counting:** orbits under local complementation (BFS over adjacency matrices) up to isomorphism (canonical forms via networkx), for all connected graphs in the graph atlas (n ≤ 7).

## Equivalence decisions (`quantum/classification/equivalence.py`)

Order of tests for each relation, and what each outcome means:

1. **Equality:** |⟨ψ|φ⟩|² ≥ 1 − ε gives `proven_equivalent` with the identity certificate. Otherwise the relation is not decided by this test.
2. **LU invariants:** sorted Schmidt spectra on every cut. A difference > s·ε gives `proven_inequivalent` with the differing cut and values as evidence.
3. **LU optimisation:** maximise |⟨φ|U₁⊗…⊗U_n|ψ⟩|² over U3 angles (L-BFGS-B, 6 restarts, `ftol` 1e-15). If 1 − F < ε, the result is `numerically_consistent` with the angles stored. The verifier can re-apply them independently.
4. **Permutations:** candidate permutations are pruned by comparing permutation-sensitive invariants (per-qubit entropies, cut spectra). The surviving ones are tested exactly (n ≤ 7).
5. **SLOCC:** for n = 3, the class (product, A-BC, B-AC, C-AB, W, GHZ) follows from local ranks and τ₃, and is complete. For other n, Schmidt ranks per cut are compared; a mismatch is a proof of SLOCC inequivalence, while equality is only necessary.
6. **LC:** if both states are stabilizer states, both are reduced to graphs and the GF(2) procedure decides.

Catalogue classification runs these tests against every catalogue entry with the same n. A state equivalent to none, with every entry `proven_inequivalent` under LU+permutation, gets novelty status **`potentially_unexplored_candidate`**. Equivalence that is not proven gives `approximately_known` or `unresolved`.

## Discovery scoring (`quantum/discovery/engine.py`)

For each accepted candidate c, every score is in [0, 1]:

| Score | Definition |
|---|---|
| validity | 1 if normalisation and all numerical checks pass, else 0 (gates all other scores) |
| entanglement | mean over cut sizes k of (mean over \|A\| = k of S(A)/k) |
| diversity | min signature distance to other accepted candidates of the job ÷ job maximum |
| preparation | 1 / (1 + entangling gates / n), from the native circuit, else the Qiskit generic-synthesis CX count (an upper bound) |
| robustness | min-over-cuts negativity after the probe channel ÷ the same quantity before |
| usefulness | (F_tel − 2/3)/(1/3) clipped to [0, 1], with F_tel the best assisted-teleportation fidelity over qubit pairs |
| distance_from_known | 0 if equivalent to a catalogue state, else d/(1+d) with d the nearest signature distance |

Weighted score = Σ wᵢ·scoreᵢ / Σ wᵢ (default wᵢ = 1). Weights can be changed after the run (re-rank). Diversity is recomputed at the end of a job because it depends on the whole accepted set.

**Deduplication:** a new candidate is compared with every accepted candidate of the job using `compare_states` (equality, LU+permutation and LC). It is rejected only if equivalence is **proven**, and the reason names the matching candidate and relation.

**Optimisation objectives** (each loss is ≥ 0 and zero exactly when the constraint holds):

- `k_uniform`: Σ over cuts |A| ≤ k of (Tr ρ_A² − 2^{−|A|}). This is zero iff the state is k-uniform; note Tr ρ_A² − 2^{−|A|} = ‖ρ_A − 𝟙/2^{|A|}‖²_F.
- `max_entanglement`: mean over all cuts of (|A| − S(A))/|A|.
- `entropy_profile`: Σ over cuts of (S(A) − target_{|A|})².
- `schmidt_ranks`: the Schmidt weight beyond the target rank per cut, plus a guard keeping the r-th coefficient non-zero.

Optional symmetry penalties (permutation or cyclic) can be added. L-BFGS-B uses `ftol` 1e-16; near-feasible solutions (loss < 1e-4) are polished with BFGS so invariants resolve at the 1e-9 level.

## Experiments

- **Fully entangled fraction:** every maximally entangled two-qubit state is, up to phase, a real combination of the magic basis {|e_i⟩}. So f = λ_max(Re T) with T_ij = ⟨e_i|ρ|e_j⟩ (exact, no optimisation). The maximising |Φ⟩ = Σ v_i|e_i⟩ equals (𝟙⊗U)|Φ⁺⟩ with U = √2·Cᵀ (C the 2×2 coefficient matrix of |Φ⟩), which is the receiver's correction. Teleportation fidelity is F = (2f + 1)/3.
- **Assisted teleportation:** for each assistant outcome m (probability p_m), the post-measurement two-qubit state ρ_m gets its own optimal correction. F = Σ p_m (2f_m + 1)/3, averaged over the six Pauli eigenstates (a 2-design). The simulator also runs the full protocol branch by branch on the density matrix and checks the result against this formula.
- **MBQC:** state-vector simulation of the 1D cluster pattern for every measurement record (2^k branches, k ≤ 10). Each branch output is compared with the target unitary applied to the input.
- **Majorization:** sorted squared Schmidt coefficients; the Nielsen test uses partial sums with tolerance ε; the Vidal probability is the min over tail-sum ratios.

## Verification (`quantum/verification/verifier.py`)

Independent re-implementations, deliberately not sharing code with the primary path:

| Check | Independent method |
|---|---|
| Normalisation of named families | SymPy exact arithmetic on the closed form → `verified_analytically` |
| Preparation circuit | Qiskit `Statevector` (bit order converted), fidelity with the stored vector |
| Partial traces / entropies | Explicit index loops (no reshape/einsum) |
| Graph-state entropies | GF(2) cut-rank (exact) → `verified_analytically` |
| Stabilizers | Qiskit `Pauli` expectation values of the claimed generators |
| Symmetry | Explicit permutation of basis indices |
| QuTiP (if installed) | `ptrace` + `entropy_vn` cross-check |
| Certificates | Re-apply permutation / LC unitaries / LU angles and recompute fidelity |
| Teleportation / MBQC / transformations | Re-simulate and compare with stored values |

A check is `verified_analytically` only when the independent method is exact. Otherwise it is `verified_numerically` with the deviation and tolerance stored as evidence.
