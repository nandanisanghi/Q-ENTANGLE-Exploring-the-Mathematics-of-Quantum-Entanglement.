"""Experiments, discovery engine, verification layer, tensor networks and benchmarks."""

import numpy as np
import pytest

from app.core.errors import Cancelled
from app.quantum import core
from app.quantum import tensor_network as TN
from app.quantum.benchmarks import suite as B
from app.quantum.discovery.engine import run_discovery
from app.quantum.experiments import mbqc as MB
from app.quantum.experiments import teleportation as T
from app.quantum.experiments import transformation as TR
from app.quantum.state_generation import families as F
from app.quantum.verification import verifier as V


def test_fully_entangled_fraction_magic_basis_vs_optimisation():
    from scipy.optimize import minimize

    from app.quantum.state_generation.circuits import u3

    r = np.random.default_rng(4)
    for _ in range(3):
        v = core.random_haar_state(3, r)
        rho = core.reduced_dm_pure(v, [0, 1], 3)
        f, u = T.fully_entangled_fraction(rho)

        def neg(x):
            uu = u3(*x)
            phi = np.kron(np.eye(2), uu) @ T.PHI_PLUS
            return -np.real(phi.conj() @ rho @ phi)

        best = min(minimize(neg, r.uniform(0, 6, 3)).fun for _ in range(8))
        assert np.isclose(f, -best, atol=1e-6)
        phi = np.kron(np.eye(2), u) @ T.PHI_PLUS
        assert np.isclose(np.real(phi.conj() @ rho @ phi), f)


def test_teleportation_bell_ghz_w():
    assert np.isclose(T.simulate_teleportation(F.bell_state().vector, 2, 0, 1)["average_fidelity"], 1)
    g = T.simulate_teleportation(F.ghz_state(3).vector, 3, 0, 2)
    assert np.isclose(g["average_fidelity"], 1) and g["resources"]["classical_bits"] == 3
    w = T.simulate_teleportation(F.w_state(3).vector, 3, 0, 2)
    assert np.isclose(w["average_fidelity"], w["analytic_prediction_ideal"])
    assert w["average_fidelity"] > 2 / 3
    prod = T.simulate_teleportation(F.basis_state(2).vector, 2, 0, 1)
    assert prod["average_fidelity"] <= 2 / 3 + 1e-9


def test_teleportation_noise_matches_analytic():
    p = 0.1
    r = T.simulate_teleportation(F.bell_state().vector, 2, 0, 1, noise={"channel": "depolarizing", "p": p})
    fe = (1 - p) ** 2 + (1 - (1 - p) ** 2) / 4
    assert np.isclose(r["average_fidelity"], (2 * fe + 1) / 3)


def test_teleportation_shots_reproducible():
    a = T.simulate_teleportation(F.w_state(3).vector, 3, 0, 1, shots=500, seed=7)["shot_estimate"]
    b = T.simulate_teleportation(F.w_state(3).vector, 3, 0, 1, shots=500, seed=7)["shot_estimate"]
    assert a == b


def test_mbqc_all_branches_exact():
    r = MB.run_1d_pattern([0.1, 0.9, -1.3, 2.2, 0.4])
    assert r["all_branches_correct"] and np.isclose(sum(b["probability"] for b in r["branches"]), 1)
    rep = V.verify_mbqc(r)
    assert rep["overall"] == V.VERIFIED_NUMERIC


def test_mbqc_euler_angles_reach_target():
    h = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
    angles = MB.euler_angles_for(h @ np.diag([1, np.exp(0.7j)]))
    u = MB._unitary_from_angles(angles)
    assert abs(np.trace(u.conj().T @ (h @ np.diag([1, np.exp(0.7j)])))) / 2 > 1 - 1e-8


def test_graph_transformation_rules_verified_by_simulation():
    r = TR.graph_operation(5, [[0, 1], [1, 2], [2, 3], [3, 4]],
                           [{"op": "lc", "vertex": 2}, {"op": "measure_z", "vertex": 0}, {"op": "measure_y", "vertex": 3}])
    assert r["all_branches_verified"]
    assert V.verify_graph_transformation(r)["overall"] == V.VERIFIED_NUMERIC


def test_majorization_and_vidal():
    ghz, prod = F.ghz_state(4).vector, F.basis_state(4).vector
    assert TR.majorization(ghz, prod, [0, 1])["deterministic_locc_possible"]
    assert not TR.majorization(prod, ghz, [0, 1])["deterministic_locc_possible"]
    assert TR.majorization(prod, ghz, [0, 1])["optimal_success_probability"] == 0
    # Bell pair from a partially entangled pair: P = 2 * min(lambda)
    a = np.array([np.sqrt(0.8), 0, 0, np.sqrt(0.2)])
    r = TR.majorization(a, F.bell_state().vector, [0])
    assert np.isclose(r["optimal_success_probability"], 0.4)
    assert V.verify_majorization(a, F.bell_state().vector, r)["overall"] == V.VERIFIED_NUMERIC


def test_slocc_feasibility():
    assert TR.slocc_feasibility(F.w_state(3).vector, F.ghz_state(3).vector)["verdict"] == "impossible"
    assert TR.slocc_feasibility(F.basis_state(3).vector, F.ghz_state(3).vector)["verdict"] == "impossible"


def test_mps_matches_dense():
    from app.quantum.state_generation.circuits import Circuit, simulate

    r = np.random.default_rng(2)
    c = Circuit(7)
    for _ in range(4):
        for q in range(7):
            c.add("ry", q, params=[float(r.uniform(0, 6))])
        for q in range(0, 6, 2):
            c.add("cx", q, q + 1)
        c.add("cz", 0, 6)  # non-adjacent: routed with swaps
    res = TN.simulate_mps(c, max_bond=64)
    assert res["exact"]
    assert np.isclose(core.fidelity_pure(simulate(c), res["_mps"].to_dense()), 1)


def test_mps_large_ghz():
    c = F.ghz_state(3).circuit.__class__(60).add("h", 0)
    for k in range(59):
        c.add("cx", k, k + 1)
    res = TN.simulate_mps(c, max_bond=4)
    assert max(res["bond_dimensions"]) == 2 and np.allclose(res["contiguous_cut_entropies"], 1)


def test_discovery_engine_graph_and_cancellation():
    out = run_discovery({"num_qubits": 4, "strategies": ["graph"], "budget": 5, "seed": 1})
    accepted = [r for r in out["records"] if r.accepted]
    rejected = [r for r in out["records"] if not r.accepted]
    # 4-qubit connected graph states fall into two LC classes: duplicates must be rejected
    assert len(accepted) == 2
    assert all("duplicate" in r.rejection_reason for r in rejected)
    assert all(r.classification["novelty_status"] == "known" for r in accepted)
    with pytest.raises(Cancelled):
        run_discovery({"num_qubits": 4, "strategies": ["circuit"], "budget": 5, "seed": 1}, should_stop=lambda: True)


def test_discovery_optimisation_finds_ame5():
    out = run_discovery({"num_qubits": 5, "strategies": ["optimization"], "budget": 1, "seed": 3,
                         "strategy_options": {"optimization": {"objective": {"type": "k_uniform", "k": 2}, "layers": 3}}})
    rec = out["records"][0]
    assert rec.signature["k_uniformity"] == 2
    assert rec.classification["novelty_status"] in ("known", "approximately_known")


def test_verification_of_reference_states():
    for gs in (F.ghz_state(4), F.cluster_state(4), F.w_state(3), F.generate("ame", 5)):
        rep = V.verify_state(gs.vector, gs.num_qubits, circuit=gs.circuit, exact=gs.exact, structure=gs.structure,
                             claims={"genuinely_multipartite_entangled": True})
        assert rep["overall"] in (V.VERIFIED_NUMERIC, V.VERIFIED_ANALYTIC), rep


def test_verification_detects_false_claims():
    gs = F.ghz_state(3)
    rep = V.verify_state(gs.vector, 3, claims={"genuinely_multipartite_entangled": False, "permutation_symmetric": False})
    assert rep["overall"] == V.FAILED
    bad_circuit = F.w_state(3).circuit
    rep = V.verify_state(gs.vector, 3, circuit=bad_circuit)
    assert rep["overall"] == V.FAILED


def test_benchmark_suite_has_no_mismatch():
    rep = B.run_all(fast=True)
    assert rep["summary"]["mismatch"] == 0, [r for r in rep["rows"] if r["status"] == "mismatch"]
    assert "# Q-ENTANGLE benchmark report" in B.to_markdown(rep)
