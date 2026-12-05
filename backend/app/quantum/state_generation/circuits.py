"""A small, dependency-free state-vector circuit simulator.

This is the *primary* simulator. Circuit/state consistency is independently
re-checked by the verification engine using Qiskit's ``Statevector`` (a separate
implementation), see :mod:`app.quantum.verification.verifier`.

Circuit JSON format::

    {"num_qubits": 3,
     "gates": [{"name": "h", "qubits": [0]},
               {"name": "cx", "qubits": [0, 1]},
               {"name": "ry", "qubits": [2], "params": [0.3]}]}
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.core.errors import ValidationFailure
from app.quantum.core import CDTYPE

SQ2 = 1 / np.sqrt(2)

_FIXED_1Q: dict[str, np.ndarray] = {
    "i": np.eye(2, dtype=CDTYPE),
    "h": np.array([[SQ2, SQ2], [SQ2, -SQ2]], dtype=CDTYPE),
    "x": np.array([[0, 1], [1, 0]], dtype=CDTYPE),
    "y": np.array([[0, -1j], [1j, 0]], dtype=CDTYPE),
    "z": np.array([[1, 0], [0, -1]], dtype=CDTYPE),
    "s": np.array([[1, 0], [0, 1j]], dtype=CDTYPE),
    "sdg": np.array([[1, 0], [0, -1j]], dtype=CDTYPE),
    "t": np.array([[1, 0], [0, np.exp(1j * np.pi / 4)]], dtype=CDTYPE),
    "tdg": np.array([[1, 0], [0, np.exp(-1j * np.pi / 4)]], dtype=CDTYPE),
    "sx": 0.5 * np.array([[1 + 1j, 1 - 1j], [1 - 1j, 1 + 1j]], dtype=CDTYPE),
}


def rx(t: float) -> np.ndarray:
    c, s = np.cos(t / 2), np.sin(t / 2)
    return np.array([[c, -1j * s], [-1j * s, c]], dtype=CDTYPE)


def ry(t: float) -> np.ndarray:
    c, s = np.cos(t / 2), np.sin(t / 2)
    return np.array([[c, -s], [s, c]], dtype=CDTYPE)


def rz(t: float) -> np.ndarray:
    return np.array([[np.exp(-1j * t / 2), 0], [0, np.exp(1j * t / 2)]], dtype=CDTYPE)


def phase(t: float) -> np.ndarray:
    return np.array([[1, 0], [0, np.exp(1j * t)]], dtype=CDTYPE)


def u3(theta: float, phi: float, lam: float) -> np.ndarray:
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    return np.array(
        [[c, -np.exp(1j * lam) * s], [np.exp(1j * phi) * s, np.exp(1j * (phi + lam)) * c]], dtype=CDTYPE
    )


_PARAM_1Q: dict[str, tuple[int, Callable[..., np.ndarray]]] = {"rx": (1, rx), "ry": (1, ry), "rz": (1, rz), "p": (1, phase), "u": (3, u3)}


def _controlled(u: np.ndarray) -> np.ndarray:
    m = np.eye(4, dtype=CDTYPE)
    m[2:, 2:] = u
    return m


_FIXED_2Q: dict[str, np.ndarray] = {
    "cx": _controlled(_FIXED_1Q["x"]),
    "cy": _controlled(_FIXED_1Q["y"]),
    "cz": np.diag([1, 1, 1, -1]).astype(CDTYPE),
    "swap": np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=CDTYPE),
}
_PARAM_2Q = {"crx": rx, "cry": ry, "crz": rz, "cp": phase}

ALIASES = {"cnot": "cx", "toffoli": "ccx", "id": "i", "u3": "u", "phase": "p"}

SUPPORTED_GATES = sorted(
    set(_FIXED_1Q) | set(_PARAM_1Q) | set(_FIXED_2Q) | set(_PARAM_2Q) | {"ccx", "ccz", "mcz"}
)
ENTANGLING = {"cx", "cy", "cz", "swap", "crx", "cry", "crz", "cp", "ccx", "ccz", "mcz"}


@dataclass
class Gate:
    name: str
    qubits: list[int]
    params: list[float] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"name": self.name, "qubits": list(self.qubits)}
        if self.params:
            d["params"] = [float(p) for p in self.params]
        return d


@dataclass
class Circuit:
    num_qubits: int
    gates: list[Gate] = field(default_factory=list)

    # builder helpers -----------------------------------------------------
    def add(self, name: str, *qubits: int, params: list[float] | None = None) -> Circuit:
        g = Gate(ALIASES.get(name.lower(), name.lower()), [int(q) for q in qubits], list(params or []))
        _validate_gate(g, self.num_qubits)
        self.gates.append(g)
        return self

    def as_dict(self) -> dict[str, Any]:
        return {"num_qubits": self.num_qubits, "gates": [g.as_dict() for g in self.gates]}

    @classmethod
    def from_dict(cls, d: dict[str, Any], max_gates: int | None = None) -> Circuit:
        try:
            n = int(d["num_qubits"])
            raw = d.get("gates", [])
        except (KeyError, TypeError, ValueError) as e:
            raise ValidationFailure(f"malformed circuit: {e}") from e
        if n < 1:
            raise ValidationFailure("circuit must have at least one qubit")
        if max_gates is not None and len(raw) > max_gates:
            raise ValidationFailure(f"circuit has {len(raw)} gates; limit is {max_gates}")
        c = cls(n)
        for i, g in enumerate(raw):
            try:
                c.add(g["name"], *g["qubits"], params=g.get("params"))
            except ValidationFailure as e:
                raise ValidationFailure(f"gate {i}: {e.message}", gate=g) from e
            except (KeyError, TypeError) as e:
                raise ValidationFailure(f"gate {i} malformed: {e}", gate=g) from e
        return c

    # metrics -------------------------------------------------------------
    def depth(self) -> int:
        level = [0] * self.num_qubits
        for g in self.gates:
            d = max(level[q] for q in g.qubits) + 1
            for q in g.qubits:
                level[q] = d
        return max(level) if level else 0

    def gate_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for g in self.gates:
            counts[g.name] = counts.get(g.name, 0) + 1
        return counts

    def entangling_count(self) -> int:
        return sum(1 for g in self.gates if g.name in ENTANGLING)

    def metrics(self) -> dict[str, Any]:
        return {
            "num_qubits": self.num_qubits,
            "gate_count": len(self.gates),
            "depth": self.depth(),
            "entangling_gate_count": self.entangling_count(),
            "gate_counts": self.gate_counts(),
        }


def _validate_gate(g: Gate, n: int) -> None:
    name = g.name
    if name not in SUPPORTED_GATES:
        raise ValidationFailure(f"unsupported gate '{name}'", supported=SUPPORTED_GATES)
    if any(q < 0 or q >= n for q in g.qubits):
        raise ValidationFailure(f"gate '{name}' acts on qubit outside 0..{n - 1}", qubits=g.qubits)
    if len(set(g.qubits)) != len(g.qubits):
        raise ValidationFailure(f"gate '{name}' has repeated qubits", qubits=g.qubits)
    arity = (
        1 if name in _FIXED_1Q or name in _PARAM_1Q
        else 2 if name in _FIXED_2Q or name in _PARAM_2Q
        else 3 if name in ("ccx", "ccz")
        else None
    )
    if arity is not None and len(g.qubits) != arity:
        raise ValidationFailure(f"gate '{name}' needs {arity} qubits, got {len(g.qubits)}")
    if name == "mcz" and len(g.qubits) < 1:
        raise ValidationFailure("mcz needs at least one qubit")
    nparams = _PARAM_1Q[name][0] if name in _PARAM_1Q else 1 if name in _PARAM_2Q else 0
    if len(g.params) != nparams:
        raise ValidationFailure(f"gate '{name}' needs {nparams} parameter(s), got {len(g.params)}")
    if not all(np.isfinite(g.params)):
        raise ValidationFailure(f"gate '{name}' has non-finite parameters")


def gate_matrix(g: Gate) -> np.ndarray:
    n = g.name
    if n in _FIXED_1Q:
        return _FIXED_1Q[n]
    if n in _PARAM_1Q:
        return _PARAM_1Q[n][1](*g.params)
    if n in _FIXED_2Q:
        return _FIXED_2Q[n]
    if n in _PARAM_2Q:
        return _controlled(_PARAM_2Q[n](*g.params))
    if n == "ccx":
        m = np.eye(8, dtype=CDTYPE)
        m[6:, 6:] = _FIXED_1Q["x"]
        return m
    if n in ("ccz", "mcz"):
        k = len(g.qubits)
        d = np.ones(2**k, dtype=CDTYPE)
        d[-1] = -1
        return np.diag(d)
    raise ValidationFailure(f"no matrix for gate {n}")


def apply_unitary(psi: np.ndarray, u: np.ndarray, qubits: list[int], n: int) -> np.ndarray:
    """Apply a k-qubit unitary ``u`` (MSB = qubits[0]) to the state ``psi``."""
    k = len(qubits)
    t = psi.reshape((2,) * n)
    ut = u.reshape((2,) * (2 * k))
    t = np.tensordot(ut, t, axes=(list(range(k, 2 * k)), qubits))
    t = np.moveaxis(t, list(range(k)), qubits)
    return t.reshape(-1)


def apply_mcz(psi: np.ndarray, qubits: list[int], n: int) -> np.ndarray:
    t = psi.reshape((2,) * n).copy()
    idx = tuple(1 if q in qubits else slice(None) for q in range(n))
    t[idx] *= -1
    return t.reshape(-1)


def simulate(circuit: Circuit, initial: np.ndarray | None = None) -> np.ndarray:
    n = circuit.num_qubits
    if initial is None:
        psi = np.zeros(2**n, dtype=CDTYPE)
        psi[0] = 1
    else:
        psi = np.asarray(initial, dtype=CDTYPE).copy()
    for g in circuit.gates:
        if g.name in ("cz", "ccz", "mcz"):
            psi = apply_mcz(psi, g.qubits, n)
        else:
            psi = apply_unitary(psi, gate_matrix(g), g.qubits, n)
    return psi
