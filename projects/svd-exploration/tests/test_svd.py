import math
import random

from svd_exploration.data import make_hilbert, make_low_rank_noisy
from svd_exploration.svd import (
    frobenius_norm,
    mat_diff,
    mat_mul,
    reconstruct_rank_k,
    thin_svd,
    transpose,
)


def _assert_orthonormal(mat: list[list[float]], tol: float = 1e-8) -> None:
    gram = mat_mul(transpose(mat), mat)
    n = len(gram)
    for i in range(n):
        for j in range(n):
            expected = 1.0 if i == j else 0.0
            assert abs(gram[i][j] - expected) < tol


def test_thin_svd_reconstructs_rectangular_matrix_and_preserves_orthogonality() -> None:
    rng = random.Random(123)
    a = make_low_rank_noisy(rows=7, cols=5, true_rank=3, noise_std=0.05, rng=rng)
    u, s, v = thin_svd(a)

    _assert_orthonormal(u)
    _assert_orthonormal(v)
    assert s == sorted(s, reverse=True)

    recon = reconstruct_rank_k(u, s, v, len(s))
    assert frobenius_norm(mat_diff(a, recon)) < 1e-9


def test_eckart_young_mirsky_frobenius_identity() -> None:
    a = make_hilbert(5)
    u, s, v = thin_svd(a)

    for k in range(1, len(s)):
        approx = reconstruct_rank_k(u, s, v, k)
        empirical = frobenius_norm(mat_diff(a, approx))
        theoretical = math.sqrt(sum(sigma * sigma for sigma in s[k:]))
        assert abs(empirical - theoretical) < 1e-9


def test_thin_svd_handles_wide_matrices() -> None:
    rng = random.Random(7)
    a = [[rng.gauss(0.0, 1.0) for _ in range(6)] for _ in range(4)]
    u, s, v = thin_svd(a)
    assert len(s) == 4
    recon = reconstruct_rank_k(u, s, v, 4)
    assert frobenius_norm(mat_diff(a, recon)) < 1e-9
