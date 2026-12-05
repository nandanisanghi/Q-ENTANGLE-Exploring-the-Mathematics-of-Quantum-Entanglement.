"""Pydantic request schemas (validated at the API boundary; documented in OpenAPI)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GenerateStateRequest(_M):
    family: str = Field(..., description="basis, product, bell, ghz, w, dicke, cluster, graph, ame, hypergraph, stabilizer, random, parameterized, symmetric, custom, circuit")
    num_qubits: int | None = Field(None, ge=1, le=20)
    params: dict[str, Any] = Field(default_factory=dict)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    name: str | None = Field(None, max_length=200)
    save: bool = True


class UploadStateRequest(_M):
    amplitudes: list[list[float]] | None = Field(None, description="[[re, im], ...] in big-endian qubit order")
    circuit: dict[str, Any] | None = None
    normalize: bool = False
    name: str | None = Field(None, max_length=200)


class EntanglementRequest(_M):
    state_id: str
    subsystem: list[int] | None = None
    subsystem_b: list[int] | None = None
    metrics: list[str] | None = None


class StateIdRequest(_M):
    state_id: str


class EquivalenceRequest(_M):
    state_a: str
    state_b: str
    allow_permutations: bool = True
    lu_optimization: bool = True


class TensorNetworkRequest(_M):
    circuit: dict[str, Any]
    max_bond: int = Field(64, ge=1, le=1024)
    cutoff: float = Field(1e-12, ge=0, le=1e-2)


class DiscoveryStartRequest(_M):
    name: str = "discovery"
    num_qubits: int = Field(..., ge=2, le=8)
    strategies: list[Literal["circuit", "graph", "hypergraph", "symmetry", "optimization"]]
    budget: int = Field(10, ge=1, le=500)
    seed: int = Field(0, ge=0, le=2**31 - 1)
    max_depth: int = Field(6, ge=1, le=60)
    max_preparation_depth: int | None = Field(None, ge=1, le=500)
    require_gme: bool = True
    weights: dict[str, float] | None = None
    noise_probe: dict[str, Any] | None = None
    strategy_options: dict[str, dict[str, Any]] | None = None


class RerankRequest(_M):
    weights: dict[str, float]


class ReferenceRequest(_M):
    citation: str = Field(..., min_length=3)
    identifier: str | None = None
    notes: str | None = None
    reviewer: str | None = None
    relevance: Literal["related", "same_state", "same_family", "different", "inconclusive"] = "related"


class NoveltyRequest(_M):
    status: Literal["potentially_unexplored_candidate", "under_review", "known_in_literature", "researcher_assessed_novel_candidate"]
    mathematical_assessment: str | None = None
    literature_scope: str | None = None
    reviewer: str | None = None


class VerificationRequest(_M):
    state_id: str | None = None
    candidate_id: str | None = None
    experiment_id: str | None = None


class NoiseModel(_M):
    channel: Literal["bit_flip", "phase_flip", "bit_phase_flip", "depolarizing", "amplitude_damping", "phase_damping"]
    p: float = Field(..., ge=0, le=1)
    qubits: list[int] | None = None


class TeleportationRequest(_M):
    name: str | None = None
    state_id: str
    sender: int = Field(..., ge=0)
    receiver: int = Field(..., ge=0)
    noise: NoiseModel | None = None
    shots: int = Field(0, ge=0, le=100000)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)
    inputs: list[tuple[float, float]] | None = Field(None, description="[(theta, phi)] Bloch angles; default: six Pauli eigenstates")
    assistant_bases: list[Literal["X", "Y", "Z"]] | None = None
    compare_bell: bool = True


class MBQCRequest(_M):
    name: str | None = None
    angles: list[float] = Field(default_factory=list, max_length=10)
    target_unitary: list[list[tuple[float, float]]] | None = None
    input_state: list[tuple[float, float]] | None = None
    noise: NoiseModel | None = None


class TransformationRequest(_M):
    name: str | None = None
    kind: Literal["majorization", "slocc", "graph", "preparation"]
    source_state_id: str | None = None
    target_state_id: str | None = None
    cut: list[int] | None = None
    num_qubits: int | None = Field(None, ge=1, le=14)
    edges: list[list[int]] | None = None
    ops: list[dict[str, Any]] | None = None
    circuit: dict[str, Any] | None = None


class NoiseRequest(_M):
    name: str | None = None
    state_id: str
    channel: Literal["bit_flip", "phase_flip", "bit_phase_flip", "depolarizing", "amplitude_damping", "phase_damping"] = "depolarizing"
    strengths: list[float] | None = None
    p_min: float = Field(0.0, ge=0, le=1)
    p_max: float = Field(0.5, ge=0, le=1)
    steps: int = Field(11, ge=2, le=101)
    qubits: list[int] | None = None
    cut: list[int] | None = None
    teleport_pair: tuple[int, int] | None = None
    seed: int | None = None


class CompareExperimentsRequest(_M):
    ids: list[str]


class BenchmarkRequest(_M):
    fast: bool = True
    name: str | None = None


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="allow")
