"""Exact linear algebra over GF(2) (integer arithmetic, no floating point)."""

from __future__ import annotations

import numpy as np


def _arr(m) -> np.ndarray:
    return (np.asarray(m, dtype=np.int64) % 2).astype(np.uint8)


def rref(m) -> tuple[np.ndarray, list[int]]:
    """Reduced row echelon form over GF(2). Returns (matrix, pivot columns)."""
    a = _arr(m).copy()
    rows, cols = a.shape
    pivots: list[int] = []
    r = 0
    for c in range(cols):
        if r >= rows:
            break
        nz = np.nonzero(a[r:, c])[0]
        if nz.size == 0:
            continue
        p = r + nz[0]
        if p != r:
            a[[r, p]] = a[[p, r]]
        for i in range(rows):
            if i != r and a[i, c]:
                a[i] ^= a[r]
        pivots.append(c)
        r += 1
    return a, pivots


def rank(m) -> int:
    a = _arr(m)
    if a.size == 0:
        return 0
    return len(rref(a)[1])


def nullspace(m) -> np.ndarray:
    """Basis of {x : m x = 0} as rows of the returned array."""
    a, piv = rref(m)
    cols = a.shape[1]
    free = [c for c in range(cols) if c not in piv]
    basis = []
    for f in free:
        v = np.zeros(cols, dtype=np.uint8)
        v[f] = 1
        for i, pc in enumerate(piv):
            if a[i, f]:
                v[pc] = 1
        basis.append(v)
    return np.array(basis, dtype=np.uint8).reshape(len(basis), cols)


def inverse(m) -> np.ndarray:
    a = _arr(m)
    n = a.shape[0]
    aug = np.concatenate([a, np.eye(n, dtype=np.uint8)], axis=1)
    r, piv = rref(aug)
    if piv[:n] != list(range(n)):
        raise ValueError("matrix is singular over GF(2)")
    return r[:, n:]


def matmul(a, b) -> np.ndarray:
    return (_arr(a).astype(np.int64) @ _arr(b).astype(np.int64) % 2).astype(np.uint8)
