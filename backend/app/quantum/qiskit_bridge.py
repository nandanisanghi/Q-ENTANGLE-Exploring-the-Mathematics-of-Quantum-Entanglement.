"""Bridge to Qiskit, used as an *independent* implementation for verification and
for generic state-preparation cost estimates.

Qiskit orders qubits little-endian (qubit 0 = least significant bit); Q-ENTANGLE
uses big-endian. We map Q-ENTANGLE qubit k -> Qiskit qubit k and reverse the
resulting amplitude order explicitly.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np

from app.quantum.state_generation.circuits import Circuit


@lru_cache
def available() -> bool:
    try:
        import qiskit  # noqa: F401
        from qiskit.quantum_info import Statevector  # noqa: F401

        return True
    except Exception:
        return False


def version() -> str | None:
    try:
        import qiskit

        return str(qiskit.__version__)
    except Exception:
        return None


def to_qiskit(c: Circuit):
    from qiskit import QuantumCircuit

    qc = QuantumCircuit(c.num_qubits)
    for g in c.gates:
        q, p = g.qubits, g.params
        name = g.name
        if name == "i":
            qc.id(q[0])
        elif name in ("h", "x", "y", "z", "s", "sdg", "t", "tdg", "sx"):
            getattr(qc, name)(q[0])
        elif name in ("rx", "ry", "rz"):
            getattr(qc, name)(p[0], q[0])
        elif name == "p":
            qc.p(p[0], q[0])
        elif name == "u":
            qc.u(p[0], p[1], p[2], q[0])
        elif name in ("cx", "cy", "cz", "swap"):
            getattr(qc, name)(q[0], q[1])
        elif name in ("crx", "cry", "crz", "cp"):
            getattr(qc, name)(p[0], q[0], q[1])
        elif name == "ccx":
            qc.ccx(q[0], q[1], q[2])
        elif name in ("ccz", "mcz"):
            if len(q) == 1:
                qc.z(q[0])
            else:
                qc.h(q[-1])
                qc.mcx(q[:-1], q[-1])
                qc.h(q[-1])
        else:  # pragma: no cover
            raise ValueError(name)
    return qc


def qiskit_statevector(c: Circuit) -> np.ndarray:
    from qiskit.quantum_info import Statevector

    sv = Statevector.from_instruction(to_qiskit(c)).data
    n = c.num_qubits
    # reverse bit order: qiskit index bit k = qubit k  ->  our index bit (n-1-k) = qubit k
    return np.asarray(sv).reshape((2,) * n).transpose(list(range(n))[::-1]).reshape(-1)


def generic_preparation_cost(psi: np.ndarray) -> dict[str, Any] | None:
    """Upper bound on preparation cost via Qiskit's generic state synthesis (CX + U basis)."""
    if not available():
        return None
    try:
        from qiskit import QuantumCircuit, transpile
        from qiskit.circuit.library import StatePreparation

        n = int(np.log2(psi.size))
        qiskit_order = psi.reshape((2,) * n).transpose(list(range(n))[::-1]).reshape(-1)
        qc = QuantumCircuit(n)
        qc.append(StatePreparation(qiskit_order), range(n))
        t = transpile(qc, basis_gates=["cx", "u"], optimization_level=1, seed_transpiler=0)
        ops = dict(t.count_ops())
        return {"method": "qiskit StatePreparation + transpile (upper bound, generic synthesis)",
                "cx_count": int(ops.get("cx", 0)), "depth": int(t.depth()), "gate_count": int(sum(ops.values()))}
    except Exception as e:  # pragma: no cover
        return {"method": "qiskit synthesis failed", "error": str(e)}
