# SVD Exploration

Numerical exploration of the Singular Value Decomposition (SVD) using a pure-Python Jacobi symmetric eigensolver and thin SVD implementation.

## Pipeline Stages

Defined in [`project.yaml`](./project.yaml) and executed in dependency order via `uv run kb run svd-exploration`:

1. **`generate-matrices`**
   - **Command:** `python -m svd_exploration.pipeline generate`
   - **Inputs:** `src/svd_exploration/data.py`, `src/svd_exploration/pipeline.py`, `configs/experiment.yaml`
   - **Outputs:** `outputs/matrices.json`
   - Generates three deterministic synthetic test matrix families: a noisy rank-3 matrix, a geometric singular-value decay matrix, and an ill-conditioned Hilbert matrix.

2. **`benchmark-svd`** *(depends on `generate-matrices`)*
   - **Command:** `python -m svd_exploration.pipeline benchmark`
   - **Inputs:** `src/svd_exploration/`, `configs/experiment.yaml`, `outputs/matrices.json`
   - **Outputs:** `outputs/metrics.json`, `outputs/singular_values.csv`, `outputs/results.md`, `outputs/figures/spectrum.svg`
   - Runs thin SVD on each dataset, checks full reconstruction error and condition numbers, verifies the Eckart–Young–Mirsky rank-$k$ error curve, and writes the SVG spectrum plot and Markdown summary tables.

Both stages declare `inputs:` and use content-addressed caching (`outputs/.cache/*.json`). Editing a file in `src/svd_exploration/` or `configs/experiment.yaml` invalidates only the affected stage(s).

## Structure

- `src/svd_exploration/svd.py` — Jacobi symmetric eigensolver, thin SVD, and rank-$k$ reconstruction.
- `src/svd_exploration/data.py` — Deterministic test matrix generators.
- `src/svd_exploration/plots.py` — Pure-Python log10 SVG spectrum chart generator.
- `src/svd_exploration/pipeline.py` — Stage CLI entrypoints (`generate`, `benchmark`).
- `configs/experiment.yaml` — Seed, matrix dimensions, noise, and decay settings.
- `tests/test_svd.py` — Numerical unit tests verifying orthogonality, reconstruction accuracy, and Eckart–Young–Mirsky identities.
- `notebooks/scratch.ipynb` — Exploratory scratchpad importing directly from `svd_exploration`.
- `report.qmd` — Quarto showcase report (renders strictly from cached `outputs/`).

## Commands

```bash
uv run kb run svd-exploration                     # Run stale/missing stages
uv run kb run svd-exploration --force             # Force full recomputation
uv run kb cache status svd-exploration            # Inspect fresh/stale status
uv run kb test svd-exploration                    # Run numerical unit tests
uv run kb show svd-exploration                    # Render & open HTML report
```
