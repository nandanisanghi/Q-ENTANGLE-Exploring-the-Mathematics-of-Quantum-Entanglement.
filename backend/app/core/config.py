"""Application configuration.

Values come from environment variables (prefix ``QE_``) with safe defaults for
local development. Runtime-tunable values (tolerance, qubit limits, ...) can also
be overridden through the Settings API; those overrides are persisted in the
database and applied on top of these defaults by :mod:`app.services.settings_service`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QE_", env_file=".env", extra="ignore")

    app_name: str = "Q-ENTANGLE"
    database_url: str = Field(default=f"sqlite:///{(BACKEND_ROOT / 'data' / 'qentangle.db').as_posix()}")
    storage_dir: Path = Field(default=BACKEND_ROOT / "data" / "arrays")
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"

    # --- resource limits ---------------------------------------------------
    max_qubits_statevector: int = 14
    max_qubits_density: int = 8
    max_circuit_gates: int = 2000
    memory_budget_mb: int = 512
    job_timeout_seconds: int = 900
    worker_threads: int = 2

    # --- numerics ----------------------------------------------------------
    tolerance: float = 1e-9
    # Separation factor: an invariant difference counts as a *proven* difference only
    # when |delta| > separation_factor * tolerance (guards against float noise).
    separation_factor: float = 1e3

    run_migrations_on_startup: bool = True


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    if s.database_url.startswith("sqlite:///"):
        Path(s.database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    return s
