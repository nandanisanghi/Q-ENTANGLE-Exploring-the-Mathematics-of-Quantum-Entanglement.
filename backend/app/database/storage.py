"""File-backed, compressed storage for state vectors (``.npz``) with SHA-256 integrity checks."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.core.errors import NumericalError


def _root() -> Path:
    from app.services.settings_service import runtime_overrides

    custom = runtime_overrides().get("storage_dir")
    p = Path(custom) if custom else get_settings().storage_dir
    p.mkdir(parents=True, exist_ok=True)
    return p


def checksum(vec: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(vec, dtype=np.complex128).tobytes()).hexdigest()


def save_vector(state_id: str, vec: np.ndarray) -> tuple[str, str]:
    path = _root() / f"{state_id}.npz"
    np.savez_compressed(path, psi=np.asarray(vec, dtype=np.complex128))
    return str(path), checksum(vec)


def load_vector(reference: str, expected_checksum: str | None = None) -> np.ndarray:
    with np.load(reference) as f:
        vec = f["psi"]
    if expected_checksum and checksum(vec) != expected_checksum:
        raise NumericalError("stored state vector failed its checksum", reference=reference)
    return vec


def delete_vector(reference: str) -> None:
    try:
        Path(reference).unlink(missing_ok=True)
    except OSError:  # pragma: no cover
        pass
