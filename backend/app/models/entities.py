"""ORM entities. Large numerical arrays live in compressed files (see app.database.storage);
rows hold the file reference plus a SHA-256 checksum."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC)


class QuantumState(Base):
    __tablename__ = "quantum_states"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    family: Mapped[str] = mapped_column(String(64), index=True)
    qubit_count: Mapped[int] = mapped_column(Integer, index=True)
    state_type: Mapped[str] = mapped_column(String(16), default="pure")
    state_data_reference: Mapped[str] = mapped_column(String(500))
    checksum: Mapped[str] = mapped_column(String(64))
    generation_method: Mapped[str] = mapped_column(String(64))
    generation_parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    random_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    circuit: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    structure: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    exact: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="lab", index=True)
    signature_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)

    analyses: Mapped[list[EntanglementAnalysis]] = relationship(back_populates="state", cascade="all, delete-orphan")


class EntanglementAnalysis(Base):
    __tablename__ = "entanglement_analyses"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    state_id: Mapped[str] = mapped_column(ForeignKey("quantum_states.id", ondelete="CASCADE"), index=True)
    metric_name: Mapped[str] = mapped_column(String(64), index=True)
    subsystem_partition: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    numerical_tolerance: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    state: Mapped[QuantumState] = relationship(back_populates="analyses")


class DiscoveryJob(Base):
    __tablename__ = "discovery_jobs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), default="discovery")
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    candidates: Mapped[list[DiscoveryCandidate]] = relationship(back_populates="job", cascade="all, delete-orphan")


class DiscoveryCandidate(Base):
    __tablename__ = "discovery_candidates"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("discovery_jobs.id", ondelete="CASCADE"), index=True)
    state_id: Mapped[str | None] = mapped_column(ForeignKey("quantum_states.id", ondelete="SET NULL"), nullable=True)
    index: Mapped[int] = mapped_column(Integer)
    strategy: Mapped[str] = mapped_column(String(32))
    accepted: Mapped[bool] = mapped_column(Boolean, default=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    candidate_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ranking_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    weighted_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    classification_status: Mapped[str] = mapped_column(String(48), default="unclassified")
    verification_status: Mapped[str] = mapped_column(String(32), default="not_yet_verified")
    novelty_assessment: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    job: Mapped[DiscoveryJob] = relationship(back_populates="candidates")
    references: Mapped[list[LiteratureReference]] = relationship(back_populates="candidate", cascade="all, delete-orphan")


class VerificationReport(Base):
    __tablename__ = "verification_reports"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    candidate_id: Mapped[str | None] = mapped_column(ForeignKey("discovery_candidates.id", ondelete="CASCADE"), nullable=True, index=True)
    state_id: Mapped[str | None] = mapped_column(ForeignKey("quantum_states.id", ondelete="CASCADE"), nullable=True, index=True)
    experiment_id: Mapped[str | None] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), nullable=True, index=True)
    claim: Mapped[str] = mapped_column(Text)
    definition: Mapped[str] = mapped_column(Text, default="")
    method: Mapped[str] = mapped_column(Text)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[str] = mapped_column(String(32), index=True)
    tolerance: Mapped[float | None] = mapped_column(Float, nullable=True)
    limitations: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200))
    experiment_type: Mapped[str] = mapped_column(String(32), index=True)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON)
    input_state_id: Mapped[str | None] = mapped_column(ForeignKey("quantum_states.id", ondelete="SET NULL"), nullable=True)
    num_qubits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    results: Mapped[dict[str, Any]] = mapped_column(JSON)
    verification_status: Mapped[str] = mapped_column(String(32), default="not_yet_verified")
    software_version: Mapped[str] = mapped_column(String(32))
    random_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    runtime: Mapped[float] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class NoiseExperiment(Base):
    __tablename__ = "noise_experiments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    experiment_id: Mapped[str | None] = mapped_column(ForeignKey("experiments.id", ondelete="CASCADE"), nullable=True)
    state_id: Mapped[str] = mapped_column(ForeignKey("quantum_states.id", ondelete="CASCADE"), index=True)
    noise_model: Mapped[str] = mapped_column(String(32))
    noise_parameters: Mapped[dict[str, Any]] = mapped_column(JSON)
    results: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LiteratureReference(Base):
    __tablename__ = "literature_references"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("discovery_candidates.id", ondelete="CASCADE"), index=True)
    citation: Mapped[str] = mapped_column(Text)
    identifier: Mapped[str | None] = mapped_column(String(300), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    relevance: Mapped[str] = mapped_column(String(32), default="related")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    candidate: Mapped[DiscoveryCandidate] = relationship(back_populates="references")


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
