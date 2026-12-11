"""Deterministic synthetic test matrix generators for SVD experiments."""

from __future__ import annotations

import random
from typing import Any

from svd_exploration.svd import Matrix, mat_mul


def make_low_rank_noisy(
    rows: int,
    cols: int,
    true_rank: int,
    noise_std: float,
    rng: random.Random,
) -> Matrix:
    left = [[rng.gauss(0.0, 1.0) for _ in range(true_rank)] for _ in range(rows)]
    right = [[rng.gauss(0.0, 1.0) for _ in range(cols)] for _ in range(true_rank)]
    clean = mat_mul(left, right)
    return [
        [clean[i][j] + rng.gauss(0.0, noise_std) for j in range(cols)]
        for i in range(rows)
    ]


def make_geometric_decay(
    rows: int,
    cols: int,
    decay_ratio: float,
    rng: random.Random,
) -> Matrix:
    """Construct a matrix with exponentially decaying singular spectrum."""
    r = min(rows, cols)
    raw = [[rng.gauss(0.0, 1.0) for _ in range(r)] for _ in range(rows)]
    # Scale each column by decay_ratio^k
    left = [[raw[i][k] * (decay_ratio**k) for k in range(r)] for i in range(rows)]
    right = [[rng.gauss(0.0, 1.0) for _ in range(cols)] for _ in range(r)]
    return mat_mul(left, right)


def make_hilbert(size: int) -> Matrix:
    return [[1.0 / (i + j + 1.0) for j in range(size)] for i in range(size)]


def generate_dataset(config: dict[str, Any]) -> dict[str, Matrix]:
    rng = random.Random(int(config.get("seed", 42)))
    rows = int(config.get("rows", 10))
    cols = int(config.get("cols", 8))
    return {
        "low_rank_noisy": make_low_rank_noisy(
            rows=rows,
            cols=cols,
            true_rank=int(config.get("low_rank_true_rank", 3)),
            noise_std=float(config.get("noise_std", 0.02)),
            rng=rng,
        ),
        "geometric_decay": make_geometric_decay(
            rows=rows,
            cols=cols,
            decay_ratio=float(config.get("decay_ratio", 0.55)),
            rng=rng,
        ),
        "hilbert": make_hilbert(int(config.get("hilbert_size", 6))),
    }
