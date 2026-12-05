"""Runtime-adjustable settings persisted in the ``app_settings`` table."""

from __future__ import annotations

import threading
from typing import Any

from app.core.config import get_settings
from app.core.errors import ValidationFailure

_cache: dict[str, Any] = {}
_lock = threading.Lock()

EDITABLE: dict[str, tuple[type, float | None, float | None]] = {
    "max_qubits_statevector": (int, 1, 20),
    "max_qubits_density": (int, 1, 10),
    "memory_budget_mb": (int, 16, 8192),
    "tolerance": (float, 1e-14, 1e-4),
    "job_timeout_seconds": (int, 10, 86400),
    "worker_threads": (int, 1, 16),
    "storage_dir": (str, None, None),
    "theme": (str, None, None),
    "default_seed": (int, 0, 2**31 - 1),
    "default_noise_channel": (str, None, None),
    "default_noise_strength": (float, 0.0, 1.0),
    "default_discovery_budget": (int, 1, 500),
}


def runtime_overrides() -> dict[str, Any]:
    with _lock:
        return dict(_cache)


def load_from_db() -> None:
    from app.database.session import SessionLocal
    from app.models.entities import AppSetting

    try:
        with SessionLocal() as db:
            rows = db.query(AppSetting).all()
            with _lock:
                _cache.clear()
                _cache.update({r.key: r.value for r in rows})
    except Exception:  # table may not exist yet
        pass


def effective_settings() -> dict[str, Any]:
    s = get_settings()
    base = {
        "max_qubits_statevector": s.max_qubits_statevector,
        "max_qubits_density": s.max_qubits_density,
        "memory_budget_mb": s.memory_budget_mb,
        "tolerance": s.tolerance,
        "job_timeout_seconds": s.job_timeout_seconds,
        "worker_threads": s.worker_threads,
        "storage_dir": str(s.storage_dir),
        "theme": "dark",
        "default_seed": 1234,
        "default_noise_channel": "depolarizing",
        "default_noise_strength": 0.05,
        "default_discovery_budget": 12,
        "database": "postgresql" if s.database_url.startswith("postgres") else "sqlite",
        "separation_factor": s.separation_factor,
        "precision": "complex128 (double precision)",
    }
    base.update(runtime_overrides())
    return base


def update(values: dict[str, Any]) -> dict[str, Any]:
    from app.database.session import SessionLocal
    from app.models.entities import AppSetting

    clean: dict[str, Any] = {}
    for k, v in values.items():
        if k not in EDITABLE:
            raise ValidationFailure(f"setting '{k}' is not editable", editable=list(EDITABLE))
        typ, lo, hi = EDITABLE[k]
        try:
            v2 = typ(v)
        except (TypeError, ValueError) as e:
            raise ValidationFailure(f"setting '{k}' must be {typ.__name__}") from e
        if lo is not None and v2 < lo or hi is not None and v2 > hi:  # type: ignore[operator]
            raise ValidationFailure(f"setting '{k}' must lie in [{lo}, {hi}]")
        clean[k] = v2
    with SessionLocal() as db:
        for k, v in clean.items():
            row = db.get(AppSetting, k)
            if row is None:
                db.add(AppSetting(key=k, value=v))
            else:
                row.value = v
        db.commit()
    with _lock:
        _cache.update(clean)
    return effective_settings()
