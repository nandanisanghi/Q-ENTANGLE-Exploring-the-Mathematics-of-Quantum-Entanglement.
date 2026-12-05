# Scientific foundations

This document states the physical and mathematical facts Q-ENTANGLE relies on, with references. [MATHEMATICAL_METHODS.md](MATHEMATICAL_METHODS.md) describes how each is computed.

## 1. States and conventions

An n-qubit pure state is a unit vector |ψ⟩ ∈ (ℂ²)^{⊗n}, stored as 2ⁿ complex128 amplitudes. Basis index b = Σ_k q_k 2^{n−1−k} (qubit 0 is the most significant bit). Mixed states (from noise) are density matrices ρ ⪰ 0 with Tr ρ = 1.

## 2. Bipartite entanglement

For a cut A|B of a pure state, the Schmidt decomposition |ψ⟩ = Σᵢ sᵢ|uᵢ⟩_A|vᵢ⟩_B gives:

- **Entanglement entropy** S(ρ_A) = −Σ sᵢ² log₂ sᵢ², the unique entanglement measure for pure bipartite states under LOCC asymptotics (Bennett, Bernstein, Popescu, Schumacher 1996).
- **Schmidt rank** r = #{sᵢ > 0}, an SLOCC monotone: r cannot increase under SLOCC (Dür, Vidal, Cirac 2000).
- **Purity** Tr ρ_A² and **linear entropy** 1 − Tr ρ_A².
- **Negativity** N = (‖ρ^{T_A}‖₁ − 1)/2 and **log-negativity** E_N = log₂‖ρ^{T_A}‖₁ (Vidal & Werner 2002). For pure states ‖ρ^{T_A}‖₁ = (Σ sᵢ)².
- **Concurrence** of two-qubit states (Wootters 1998): C = max(0, λ₁−λ₂−λ₃−λ₄) with λᵢ the decreasing square roots of the eigenvalues of ρ(σ_y⊗σ_y)ρ*(σ_y⊗σ_y).
- **Mutual information** I(A:B) = S(A) + S(B) − S(AB).

## 3. Multipartite entanglement

- **Genuine multipartite entanglement (GME).** A pure state is GME iff it is not a product across *any* bipartition, i.e. every bipartition has non-zero entanglement entropy. For mixed states we use the projector witness W = α𝟙 − |ψ⟩⟨ψ| with α the largest squared Schmidt coefficient over all bipartitions; F = ⟨ψ|ρ|ψ⟩ > α certifies GME (Bourennane et al., PRL 92, 087902 (2004)).
- **k-uniform and AME states.** |ψ⟩ is k-uniform if every k-qubit marginal is maximally mixed; it is *absolutely maximally entangled* (AME) if k = ⌊n/2⌋ (Scott 2004; Helwig et al. 2012). AME(5,2) is realised by the 5-cycle graph state (the five-qubit code state).
- **Three-tangle** τ₃ = 4|d₁ − 2d₂ + 4d₃| (Coffman, Kundu, Wootters 2000), an SL(2)^{⊗3} invariant: τ₃(GHZ) = 1, τ₃(W) = 0.
- **n-tangle** τ_n = |⟨ψ*|σ_y^{⊗n}|ψ⟩|² for even n (Wong & Christensen 2001).
- **Geometric measure** E_G = 1 − max_{product φ}|⟨φ|ψ⟩|² (Wei & Goldbart 2003). Known values: E_G(GHZ_n) = 1/2, E_G(W_n) = 1 − ((n−1)/n)^{n−1}, E_G(D(n,k)) = 1 − C(n,k)(k/n)^k((n−k)/n)^{n−k}.
- **Quantum Fisher information** for collective generators J_α = ½Σσ_α^{(i)}. F_Q > n certifies multipartite entanglement useful for metrology, and GHZ_n reaches the Heisenberg value n² (Pezzé & Smerzi 2009).

## 4. Equivalence classes

| Relation | Group | Decision procedure used |
|---|---|---|
| Equality | phases | \|⟨ψ\|φ⟩\| = 1 |
| LU | U(2)^{⊗n} | Necessary: equal Schmidt spectra on every cut (invariants) → proof of *in*equivalence. Sufficient: explicit local unitaries found by optimisation and checked. |
| LU + permutation | U(2)^{⊗n} ⋊ S_n | As above, with invariants pruned over permutations (n ≤ 7). |
| SLOCC | GL(2)^{⊗n} | 3 qubits: complete classification into product / biseparable / W / GHZ (Dür, Vidal, Cirac 2000). In general: Schmidt ranks on all cuts are necessary invariants. |
| LC | local Clifford | Stabilizer/graph states: Van den Nest, Dehaene, De Moor (2004) reduce LC-equivalence of graphs to a linear system over GF(2). |

Every graph state is LC-equivalent to a graph state, and every stabilizer state is LC-equivalent to a graph state (Van den Nest et al. 2004). The numbers of LC classes of connected graphs up to isomorphism for n = 2…7 are 1, 1, 2, 4, 11, 26 (Hein, Eisert, Briegel 2004); the benchmark suite reproduces them.

## 5. Stabilizer and graph states

A graph state |G⟩ = ∏_{(a,b)∈E} CZ_{ab}|+⟩^{⊗n}. Its entanglement entropy across A|B equals the GF(2) rank of the off-diagonal adjacency block Γ_{AB} (the *cut-rank*; Hein, Eisert, Briegel 2004). Local complementation τ_a (complement the neighbourhood of a) is realised by local Cliffords. Pauli Z/Y measurements map graph states to graph states with known local corrections.

The **stabilizer Rényi entropy** M₂ = −log₂(Σ_P ⟨ψ|P|ψ⟩⁴ / 2ⁿ) (Leone, Oliviero, Hamma 2022) vanishes exactly on stabilizer states and quantifies non-stabilizerness ("magic").

## 6. Hypergraph states

|H⟩ = ∏_{e∈E} C^{|e|}Z_e |+⟩^{⊗n} (Rossi et al. 2013). For hyperedges of size ≥ 3 they are generally not stabilizer states and can lie outside the LC orbits of graph states.

## 7. Tasks

- **Teleportation.** With a two-qubit resource ρ, the optimal average fidelity of standard teleportation is F = (2f + 1)/3, where f is the fully entangled fraction (Horodecki³ 1999). The classical (measure-and-prepare) limit is 2/3. In *assisted* teleportation, the other parties measure and broadcast outcomes, and the receiver corrects conditionally (Karlsson & Bourennane 1998). The average over a 2-design (the six Pauli eigenstates) equals the Haar average.
- **MBQC.** In the 1D cluster model, measuring qubit k in the XY plane at angle φ implements J(φ) = H·P(−φ) up to a Pauli byproduct. A byproduct already on the input propagates as J(φ) X^a Z^b ∝ Z^a X^b J((−1)^a φ). So the next measurement angle is adapted to (−1)^a φ, and X and Z byproducts swap roles at each step (Raussendorf & Briegel 2001).
- **LOCC transformations.** A bipartite pure state |ψ⟩ converts deterministically into |φ⟩ iff λ_ψ ≺ λ_φ (Nielsen 1999). Otherwise the optimal success probability is P = min_l (Σ_{i≥l} λ_ψ,i)/(Σ_{i≥l} λ_φ,i) (Vidal 1999).

## 8. Noise

Single-qubit Kraus channels: bit flip, phase flip, bit-phase flip, depolarizing ρ → (1−p)ρ + p𝟙/2, amplitude damping, phase damping. They are applied independently to each chosen qubit. This is an idealised i.i.d. model, not a device model.

## References

- Bennett, Bernstein, Popescu, Schumacher, PRA 53, 2046 (1996)
- Bennett et al., PRL 70, 1895 (1993) — teleportation
- Bourennane et al., PRL 92, 087902 (2004) — GME witnesses
- Coffman, Kundu, Wootters, PRA 61, 052306 (2000) — three-tangle
- Dür, Vidal, Cirac, PRA 62, 062314 (2000) — 3-qubit SLOCC classes
- Hein, Eisert, Briegel, PRA 69, 062311 (2004) — graph states, LC classes
- Helwig et al., PRA 86, 052335 (2012) — AME states
- Horodecki, Horodecki, Horodecki, PRA 60, 1888 (1999) — teleportation fidelity
- Karlsson & Bourennane, PRA 58, 4394 (1998) — controlled teleportation
- Leone, Oliviero, Hamma, PRL 128, 050402 (2022) — stabilizer Rényi entropy
- Markham, Miyake, Virmani, NJP 9, 194 (2007) — geometric measure of cluster states
- Nielsen, PRL 83, 436 (1999); Vidal, PRL 83, 1046 (1999) — majorization
- Pezzé & Smerzi, PRL 102, 100401 (2009) — QFI and entanglement
- Raussendorf & Briegel, PRL 86, 5188 (2001) — one-way computer
- Rossi et al., NJP 15, 113022 (2013) — hypergraph states
- Scott, PRA 69, 052330 (2004) — k-uniform states
- Van den Nest, Dehaene, De Moor, PRA 69, 022316 (2004); PRA 70, 034302 (2004) — LC equivalence
- Vidal & Werner, PRA 65, 032314 (2002) — negativity
- Wei & Goldbart, PRA 68, 042307 (2003) — geometric measure
- Wong & Christensen, PRA 63, 044301 (2001) — n-tangle
- Wootters, PRL 80, 2245 (1998) — concurrence
