"""Stabilizer formalism, multipartite structure and equivalence classification."""

import numpy as np
import pytest

from app.quantum import core
from app.quantum import stabilizer as S
from app.quantum.classification import equivalence as E
from app.quantum.multipartite import analyzer as A
from app.quantum.state_generation import families as F
from app.quantum.state_generation.circuits import u3


def test_lc_class_counts_match_literature():
    # Hein, Eisert, Briegel (2004): connected graphs up to LC + isomorphism
    assert [S.count_lc_classes_connected(n) for n in range(2, 7)] == [1, 1, 2, 4, 11]


@pytest.mark.parametrize("n", [4, 5, 6])
def test_graph_entropy_equals_cut_rank(n):
    edges = F.named_graph_edges(n, "random", seed=n, p=0.6)
    gs = F.graph_state(n, edges)
    a = S.adjacency(n, edges)
    for cut in core.all_bipartitions(n):
        assert np.isclose(core.entropy_from_spectrum(core.schmidt_coefficients(gs.vector, cut, n) ** 2), S.cut_rank_entropy(a, cut))


def test_stabilizer_detection_and_magic():
    assert S.is_stabilizer_state(F.ghz_state(4).vector, 4)
    assert S.is_stabilizer_state(F.random_clifford_state(5, seed=2).vector, 5)
    assert not S.is_stabilizer_state(F.w_state(3).vector, 3)
    assert np.isclose(S.stabilizer_renyi_entropy(F.cluster_state(4).vector, 4), 0, atol=1e-10)
    assert S.stabilizer_renyi_entropy(F.hypergraph_state(3, [[0, 1, 2]]).vector, 3) > 0.1


def test_stabilizer_from_generators_roundtrip():
    gens = ["+XZI", "+ZXZ", "+IZX"]  # linear 3-cluster
    v = S.state_from_generators(gens)
    assert core.fidelity_pure(v, F.cluster_state(3).vector) > 1 - 1e-12
    with pytest.raises(Exception):
        S.state_from_generators(["XI", "ZI"])  # anticommuting


def test_tableau_to_graph_preserves_entanglement():
    rc = F.random_clifford_state(6, seed=11)
    g = S.graph_from_state(rc.vector, 6)
    assert g is not None
    gv = F.graph_state(6, S.edges_from_adjacency(g[0])).vector
    p1 = [p["entropy"] for p in A.bipartition_profile(rc.vector, 6)]
    p2 = [p["entropy"] for p in A.bipartition_profile(gv, 6)]
    assert np.allclose(p1, p2)


def test_lc_equivalence_certificate_and_negative_case():
    star = S.adjacency(4, [[0, 1], [0, 2], [0, 3]])
    complete = S.adjacency(4, [[i, j] for i in range(4) for j in range(i + 1, 4)])
    path = S.adjacency(4, [[0, 1], [1, 2], [2, 3]])
    r = S.lc_equivalence(star, complete)
    assert r["equivalent"] is True
    assert S.lc_equivalence(star, path)["equivalent"] is False
    # local complementation must always give an LC-equivalent graph
    assert S.lc_equivalence(path, S.local_complement(path, 1))["equivalent"] is True


def test_three_tangle_and_slocc():
    assert np.isclose(A.three_tangle(F.ghz_state(3).vector), 1)
    assert np.isclose(A.three_tangle(F.w_state(3).vector), 0)
    assert E.three_qubit_slocc_class(F.ghz_state(3).vector, 1e-9) == "GHZ"
    assert E.three_qubit_slocc_class(F.w_state(3).vector, 1e-9) == "W"
    bisep = np.kron(np.array([1, 0]), F.bell_state().vector)
    assert E.three_qubit_slocc_class(bisep, 1e-9) == "A-BC"
    assert E.three_qubit_slocc_class(F.basis_state(3).vector, 1e-9) == "A-B-C"


def test_compare_states_statuses():
    g, w = F.ghz_state(3).vector, F.w_state(3).vector
    star = F.graph_state(3, [[0, 1], [0, 2]]).vector
    assert E.compare_states(g, w)["overall_status"] == E.PROVEN_INEQ
    assert E.compare_states(g, star)["overall_status"] == E.PROVEN_EQ
    assert E.compare_states(g, g * np.exp(0.3j))["overall_status"] == E.PROVEN_EQ
    # random LU-rotated state: only a numerical certificate is possible
    r = np.random.default_rng(3)
    psi = core.random_haar_state(3, r)
    phi = psi
    for q in range(3):
        phi = A._apply_1q(phi, u3(*r.uniform(0, 6, 3)), q, 3)
    res = E.compare_states(psi, phi)
    assert res["relations"]["lu"]["status"] == E.NUM_CONSISTENT
    assert res["relations"]["slocc"]["status"] == E.PROVEN_EQ  # both GHZ class (generic)


def test_permutation_equivalence_is_detected():
    psi = core.random_haar_state(4, np.random.default_rng(9))
    phi = core.permute_qubits(psi, [2, 3, 0, 1], 4)
    res = E.compare_states(psi, phi, run_lu_optimization=False)
    assert res["relations"]["lu_up_to_permutation"]["status"] == E.PROVEN_EQ


def test_catalogue_classification():
    ring5 = F.cluster_state(5, "ring").vector
    res = E.classify_against_catalogue(ring5)
    assert res["novelty_status"] == "known"
    rnd = core.random_haar_state(4, np.random.default_rng(1))
    res = E.classify_against_catalogue(rnd)
    assert res["novelty_status"] == "potentially_unexplored_candidate"
    assert "NOT a novelty claim" in res["novelty_note"]


def test_signature_does_not_claim_equivalence():
    sig = A.entanglement_signature(F.ghz_state(4).vector, 4)
    assert sig["genuinely_multipartite_entangled"] and sig["k_uniformity"] == 1
    assert sig["stabilizer"]["is_stabilizer_state"]
    assert sig["symmetry"]["permutation_symmetric"] and sig["symmetry"]["symmetry_group_order"] == 24


def test_product_factorisation():
    psi = np.kron(F.bell_state().vector, np.kron(np.array([1, 0]), F.bell_state().vector))
    blocks = A.product_factorization(psi, 5)
    assert sorted(map(tuple, blocks)) == [(0, 1), (2,), (3, 4)]


def test_geometric_measure_known_values():
    assert np.isclose(A.geometric_measure(F.ghz_state(3).vector, 3)["value"], 0.5, atol=1e-6)
    assert np.isclose(A.geometric_measure(F.w_state(3).vector, 3)["value"], 5 / 9, atol=1e-6)
