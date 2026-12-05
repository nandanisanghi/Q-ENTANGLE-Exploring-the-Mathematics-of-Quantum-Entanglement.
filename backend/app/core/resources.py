"""Resource estimation and enforcement.

State-vector simulation of n qubits needs 16 * 2**n bytes (complex128); a density
matrix needs 16 * 4**n bytes. Every request that allocates such objects passes
through :func:`check_statevector` / :func:`check_density` *before* allocating.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings
from app.core.errors import ResourceLimitExceeded

BYTES_PER_AMPLITUDE = 16  # complex128


@dataclass(frozen=True)
class MemoryEstimate:
    qubits: int
    representation: str
    bytes: int
    working_factor: int

    @property
    def megabytes(self) -> float:
        return self.bytes * self.working_factor / 2**20

    def as_dict(self) -> dict[str, object]:
        return {
            "qubits": self.qubits,
            "representation": self.representation,
            "base_bytes": self.bytes,
            "working_factor": self.working_factor,
            "estimated_mb": round(self.megabytes, 4),
        }


def estimate(qubits: int, representation: str = "statevector", working_factor: int = 4) -> MemoryEstimate:
    if representation == "statevector":
        b = BYTES_PER_AMPLITUDE * 2**qubits
    elif representation == "density":
        b = BYTES_PER_AMPLITUDE * 4**qubits
    else:
        raise ValueError(representation)
    return MemoryEstimate(qubits, representation, b, working_factor)


def _overrides() -> dict[str, Any]:
    # Imported lazily to avoid a DB dependency in pure-math code paths.
    try:
        from app.services.settings_service import runtime_overrides

        return runtime_overrides()
    except Exception:  # pragma: no cover - settings service unavailable
        return {}


def max_qubits(representation: str) -> int:
    s = get_settings()
    o = _overrides()
    if representation == "density":
        return int(o.get("max_qubits_density", s.max_qubits_density))  # type: ignore[arg-type]
    return int(o.get("max_qubits_statevector", s.max_qubits_statevector))  # type: ignore[arg-type]


def check_statevector(qubits: int, working_factor: int = 4) -> MemoryEstimate:
    return _check(qubits, "statevector", working_factor)


def check_density(qubits: int, working_factor: int = 4) -> MemoryEstimate:
    return _check(qubits, "density", working_factor)


def _check(qubits: int, representation: str, working_factor: int) -> MemoryEstimate:
    if qubits < 1:
        raise ResourceLimitExceeded("qubit count must be >= 1", qubits=qubits)
    limit = max_qubits(representation)
    if qubits > limit:
        raise ResourceLimitExceeded(
            f"{qubits} qubits exceeds the configured {representation} limit of {limit}",
            qubits=qubits,
            limit=limit,
            representation=representation,
        )
    est = estimate(qubits, representation, working_factor)
    budget = int(_overrides().get("memory_budget_mb", get_settings().memory_budget_mb))  # type: ignore[arg-type]
    if est.megabytes > budget:
        raise ResourceLimitExceeded(
            f"estimated memory {est.megabytes:.1f} MB exceeds budget {budget} MB",
            estimate=est.as_dict(),
            budget_mb=budget,
        )
    return est


def tolerance() -> float:
    o = _overrides()
    return float(o.get("tolerance", get_settings().tolerance))  # type: ignore[arg-type]
