"""Unit and property-based tests of the core mathematics."""

from math import log2

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.errors import NumericalError, ValidationFailure
from app.quantum import core
from app.quantum.entanglement import measures as M
from app.quantum.noise.channels import CHANNEL_INFO, apply_noise, kraus
from app.quantum.state_generation import families as F
from app.quantum.state_generation.circuits import Circuit, simulate
from app.quantum.verification.verifier import loop_partial_trace, loop_permute


def h2(p):
    return -p * log2(p) - (1 - p) * log2(1 - p)


# ---------------------------------------------------------------- validation
def test_normalisation_and_dimension_checks():
    assert core.is_normalized(F.ghz_state(4).vector)
    with pytest.raises(ValidationFailure):
        core.as_ket([1, 0, 0])  # not a power of two
    with pytest.raises(ValidationFailure):
        F.custom_vector([1, 1, 0, 0])  # unnormalised without normalize flag
    v = F.custom_vector([1, 1, 0, 0], normalize_input=True).vector
    assert core.is_normalized(v)


def test_density_matrix_validity():
    rho = core.ket_to_dm(F.w_state(3).vector)
    c = core.density_checks(rho)
    assert c["hermitian"] and c["unit_trace"] and c["positive_semidefinite"]
    bad = rho.copy()
    bad[0, 1] += 0.3
    with pytest.raises(ValidationFailure):
        core.validate_density(bad)


def test_clean_spectrum_raises_on_significant_negative():
    with pytest.raises(NumericalError):
        core.clean_spectrum(np.array([0.6, 0.5, -0.1]), 1e-9)
    assert core.clean_spectrum(np.array([1.0, -1e-15]), 1e-9).min() == 0.0


# ---------------------------------------------------------------- partial trace
def test_partial_trace_methods_agree(rng):
    psi = core.random_haar_state(5, rng)
    rho = core.ket_to_dm(psi)
    for keep in ([0], [1, 3], [0, 2, 4], [4]):
        a = core.reduced_dm_pure(psi, keep, 5)
        b = core.reduced_dm(rho, keep, 5)
        c = loop_partial_trace(psi, keep, 5)
        assert np.allclose(a, b, atol=1e-12) and np.allclose(a, c, atol=1e-12)
        assert np.isclose(np.trace(a).real, 1)


def test_permutation_helpers_agree(rng):
    psi = core.random_haar_state(4, rng)
    perm = [2, 0, 3, 1]
    assert np.allclose(core.permute_qubits(psi, perm, 4), loop_permute(psi, perm, 4))


# ---------------------------------------------------------------- known values
def test_bell_state_values():
    b = F.bell_state().vector
    rho = core.ket_to_dm(b)
    assert np.isclose(M.entropy_metric(b, [0]).value, 1)
    assert np.isclose(M.concurrence(rho), 1)
    assert np.isclose(M.negativity(rho, [0], 2), 0.5)
    assert np.isclose(M.log_negativity(rho, [0], 2), 1)
    assert np.isclose(M.purity(core.reduced_dm(rho, [0], 2)), 0.5)
    assert np.isclose(M.linear_entropy(core.reduced_dm(rho, [0], 2)), 0.5)


@pytest.mark.parametrize("n", [3, 4, 5, 6])
def test_ghz_and_w_entropies(n):
    g = F.ghz_state(n).vector
    for cut in core.all_bipartitions(n):
        assert np.isclose(core.entropy_from_spectrum(core.schmidt_coefficients(g, cut, n) ** 2), 1)
        assert core.schmidt_rank(core.schmidt_coefficients(g, cut, n)) == 2
    w = F.w_state(n).vector
    assert np.isclose(core.entropy_from_spectrum(core.schmidt_coefficients(w, [0], n) ** 2), h2(1 / n))


def test_dicke_state_single_qubit_entropy():
    d = F.dicke_state(4, 2).vector
    assert np.isclose(core.entropy_from_spectrum(core.schmidt_coefficients(d, [0], 4) ** 2), 1)


def test_schmidt_decomposition_reconstructs_state(rng):
    psi = core.random_haar_state(4, rng)
    u, s, vh = core.schmidt_decomposition(psi, [0, 2], 4)
    m = (u * s) @ vh
    assert np.allclose(m, core.bipartition_matrix(psi, [0, 2], 4))
    assert np.isclose(np.sum(s**2), 1)


def test_concurrence_of_werner_like_state():
    b = core.ket_to_dm(F.bell_state().vector)
    for p in (0.0, 0.2, 0.5, 0.9):
        rho = p * b + (1 - p) * np.eye(4) / 4
        assert np.isclose(M.concurrence(rho), max(0, (3 * p - 1) / 2), atol=1e-10)


def test_mutual_information_bell():
    rho = core.ket_to_dm(F.bell_state().vector)
    assert np.isclose(M.mutual_information(rho, [0], [1], 2), 2)


def test_qfi_ghz_heisenberg_and_product():
    assert np.isclose(M.qfi_metric(F.ghz_state(4).vector).value, 16)
    prod = F.product_state(4, [[np.pi / 2, 0]] * 4).vector  # |+>^4
    assert np.isclose(M.qfi_metric(prod).value, 4)  # shot-noise limit N


def test_mixed_qfi_matches_pure_formula():
    g = F.ghz_state(3).vector
    ops = M.collective_spin_ops(3)
    f_pure = M.qfi_matrix(g, ops, True)
    f_mixed = M.qfi_matrix(core.ket_to_dm(g), ops, False)
    assert np.allclose(f_pure, f_mixed, atol=1e-8)


# ---------------------------------------------------------------- circuits
def test_circuit_simulation_against_qiskit(rng):
    from app.quantum import qiskit_bridge

    if not qiskit_bridge.available():
        pytest.skip("qiskit unavailable")
    c = Circuit(4)
    for _ in range(5):
        for q in range(4):
            c.add("ry", q, params=[float(rng.uniform(0, 6))])
            c.add("t", q)
        c.add("cx", 0, 2).add("cz", 1, 3).add("swap", 0, 3).add("crz", 2, 1, params=[0.7]).add("ccx", 0, 1, 3)
    assert np.isclose(core.fidelity_pure(simulate(c), qiskit_bridge.qiskit_statevector(c)), 1, atol=1e-12)


def test_circuit_validation_errors():
    with pytest.raises(ValidationFailure):
        Circuit.from_dict({"num_qubits": 2, "gates": [{"name": "foo", "qubits": [0]}]})
    with pytest.raises(ValidationFailure):
        Circuit.from_dict({"num_qubits": 2, "gates": [{"name": "cx", "qubits": [0, 5]}]})
    with pytest.raises(ValidationFailure):
        Circuit.from_dict({"num_qubits": 2, "gates": [{"name": "rx", "qubits": [0]}]})


@pytest.mark.parametrize("family,n", [("ghz", 5), ("w", 5), ("cluster", 5), ("bell", 2), ("hypergraph", 4)])
def test_preparation_circuits_reproduce_states(family, n):
    gs = F.generate(family, n)
    assert gs.circuit is not None
    assert np.isclose(core.fidelity_pure(simulate(gs.circuit), gs.vector), 1)


# ---------------------------------------------------------------- noise
@pytest.mark.parametrize("channel", list(CHANNEL_INFO))
def test_noise_channels_are_cptp(channel):
    ks = kraus(channel, 0.3)
    s = sum(k.conj().T @ k for k in ks)
    assert np.allclose(s, np.eye(2))
    rho = apply_noise(core.ket_to_dm(F.w_state(3).vector), channel, 0.3, None, 3)
    c = core.density_checks(rho)
    assert c["hermitian"] and c["unit_trace"] and c["positive_semidefinite"]


def test_dephasing_ghz_analytic():
    for n in (3, 4):
        rho = apply_noise(core.ket_to_dm(F.ghz_state(n).vector), "phase_flip", 0.2, None, n)
        assert np.isclose(core.fidelity_pure_mixed(F.ghz_state(n).vector, rho), (1 + 0.6**n) / 2)


def test_full_depolarizing_destroys_entanglement():
    rho = apply_noise(core.ket_to_dm(F.bell_state().vector), "depolarizing", 1.0, None, 2)
    assert np.allclose(rho, np.eye(4) / 4)


# ---------------------------------------------------------------- property-based
complex_vec = st.lists(st.tuples(st.floats(-1, 1), st.floats(-1, 1)), min_size=16, max_size=16)


@settings(max_examples=40, deadline=None)
@given(complex_vec)
def test_property_entropy_symmetry_and_bounds(amps):
    v = np.array([complex(a, b) for a, b in amps])
    if np.linalg.norm(v) < 1e-3:
        return
    psi = v / np.linalg.norm(v)
    for cut in ([0], [0, 1], [1, 3]):
        comp = [q for q in range(4) if q not in cut]
        s_a = core.entropy_from_spectrum(core.schmidt_coefficients(psi, cut, 4) ** 2)
        s_b = core.entropy_from_spectrum(core.schmidt_coefficients(psi, comp, 4) ** 2)
        assert abs(s_a - s_b) < 1e-8  # pure state: S(A) = S(B)
        assert -1e-12 <= s_a <= min(len(cut), 4 - len(cut)) + 1e-9
        p = M.purity(core.reduced_dm_pure(psi, cut, 4))
        assert 2 ** -len(cut) - 1e-9 <= p <= 1 + 1e-9


@settings(max_examples=30, deadline=None)
@given(complex_vec)
def test_property_negativity_pure_identity(amps):
    v = np.array([complex(a, b) for a, b in amps])
    if np.linalg.norm(v) < 1e-3:
        return
    psi = v / np.linalg.norm(v)
    fast = M.negativity_pure(core.schmidt_coefficients(psi, [0, 1], 4))
    full = M.negativity(core.ket_to_dm(psi), [0, 1], 4)
    assert abs(fast - full) < 1e-9


@settings(max_examples=30, deadline=None)
@given(st.integers(0, 10_000))
def test_property_local_unitaries_preserve_spectra(seed):
    from app.quantum.multipartite.analyzer import _apply_1q
    from app.quantum.state_generation.circuits import u3

    r = np.random.default_rng(seed)
    psi = core.random_haar_state(4, r)
    phi = psi
    for q in range(4):
        phi = _apply_1q(phi, u3(*r.uniform(0, 6, 3)), q, 4)
    for cut in core.all_bipartitions(4):
        assert np.allclose(core.schmidt_coefficients(psi, cut, 4), core.schmidt_coefficients(phi, cut, 4), atol=1e-10)
