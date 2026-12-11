"""Jacobi symmetric eigensolver and thin SVD implementation in pure Python."""

from __future__ import annotations

import math
from typing import Sequence

Matrix = list[list[float]]


def transpose(a: Sequence[Sequence[float]]) -> Matrix:
    if not a:
        return []
    rows, cols = len(a), len(a[0])
    return [[float(a[r][c]) for r in range(rows)] for c in range(cols)]


def mat_mul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> Matrix:
    m, k = len(a), len(a[0])
    n = len(b[0])
    bt = transpose(b)
    return [
        [sum(a[i][t] * bt[j][t] for t in range(k)) for j in range(n)]
        for i in range(m)
    ]


def mat_diff(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> Matrix:
    return [
        [a[i][j] - b[i][j] for j in range(len(a[0]))]
        for i in range(len(a))
    ]


def frobenius_norm(a: Sequence[Sequence[float]]) -> float:
    return math.sqrt(sum(val * val for row in a for val in row))


def identity(n: int) -> Matrix:
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def jacobi_symmetric_eigen(
    sym: Sequence[Sequence[float]],
    *,
    tol: float = 1e-12,
    max_sweeps: int = 100,
) -> tuple[list[float], Matrix]:
    """Compute eigenvalues and orthonormal eigenvectors of a real symmetric matrix.

    Returns (eigenvalues_descending, eigenvectors_as_columns).
    """
    n = len(sym)
    a = [[float(sym[i][j]) for j in range(n)] for i in range(n)]
    v = identity(n)

    for _ in range(max_sweeps):
        max_off = 0.0
        for p in range(n - 1):
            for q in range(p + 1, n):
                apq = a[p][q]
                if abs(apq) > max_off:
                    max_off = abs(apq)
                if abs(apq) <= tol:
                    continue
                app = a[p][p]
                aqq = a[q][q]
                tau = (aqq - app) / (2.0 * apq)
                t = (
                    math.copysign(1.0 / (abs(tau) + math.hypot(1.0, tau)), tau)
                    if tau != 0.0
                    else 1.0
                )
                c = 1.0 / math.hypot(1.0, t)
                s = t * c

                a[p][p] = app - t * apq
                a[q][q] = aqq + t * apq
                a[p][q] = 0.0
                a[q][p] = 0.0

                for r in range(n):
                    if r != p and r != q:
                        arp = a[r][p]
                        arq = a[r][q]
                        a[r][p] = c * arp - s * arq
                        a[p][r] = a[r][p]
                        a[r][q] = s * arp + c * arq
                        a[q][r] = a[r][q]

                for r in range(n):
                    vrp = v[r][p]
                    vrq = v[r][q]
                    v[r][p] = c * vrp - s * vrq
                    v[r][q] = s * vrp + c * vrq
        if max_off <= tol:
            break

    order = sorted(range(n), key=lambda idx: a[idx][idx], reverse=True)
    evals = [a[idx][idx] for idx in order]
    evecs = [[v[r][idx] for idx in order] for r in range(n)]
    return evals, evecs


def _orthonormal_complete(columns: list[list[float]], dim: int) -> list[list[float]]:
    """Extend a list of orthonormal vectors in R^dim using modified Gram-Schmidt."""
    basis = [list(col) for col in columns]
    for e_idx in range(dim):
        if len(basis) >= dim:
            break
        cand = [1.0 if i == e_idx else 0.0 for i in range(dim)]
        for b in basis:
            proj = sum(cand[i] * b[i] for i in range(dim))
            cand = [cand[i] - proj * b[i] for i in range(dim)]
        norm = math.sqrt(sum(x * x for x in cand))
        if norm > 1e-10:
            basis.append([x / norm for x in cand])
    return basis


def thin_svd(a: Sequence[Sequence[float]]) -> tuple[Matrix, list[float], Matrix]:
    """Compute the thin SVD A = U * diag(S) * V^T for an m x n matrix (m >= n).

    If m < n, computes SVD of A^T and swaps U and V.
    Returns (U [m x r], singular_values [r], V [n x r]) where r = min(m, n).
    """
    m, n = len(a), len(a[0])
    if m < n:
        u_t, s, v_t = thin_svd(transpose(a))
        return v_t, s, u_t

    at = transpose(a)
    ata = mat_mul(at, a)
    evals, v = jacobi_symmetric_eigen(ata)
    s = [math.sqrt(max(ev, 0.0)) for ev in evals]

    av = mat_mul(a, v)
    u_cols: list[list[float]] = []
    for j, sigma in enumerate(s):
        if sigma > 1e-12:
            u_cols.append([av[i][j] / sigma for i in range(m)])
        else:
            break

    if len(u_cols) < n:
        completed = _orthonormal_complete(u_cols, m)
        u_cols = completed[:n]

    u = [[u_cols[j][i] for j in range(n)] for i in range(m)]
    return u, s, v


def reconstruct_rank_k(
    u: Sequence[Sequence[float]],
    s: Sequence[float],
    v: Sequence[Sequence[float]],
    k: int,
) -> Matrix:
    """Compute the rank-k approximation A_k = sum_{i=0}^{k-1} s_i u_i v_i^T."""
    m = len(u)
    n = len(v)
    k = min(k, len(s))
    result = [[0.0 for _ in range(n)] for _ in range(m)]
    for t in range(k):
        sigma = s[t]
        for i in range(m):
            su = sigma * u[i][t]
            row = result[i]
            for j in range(n):
                row[j] += su * v[j][t]
    return result
