"""Stage entrypoints for the svd-exploration computational pipeline."""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

import yaml

from svd_exploration.data import generate_dataset
from svd_exploration.plots import render_spectrum_svg
from svd_exploration.svd import frobenius_norm, mat_diff, reconstruct_rank_k, thin_svd

CONFIG_PATH = Path("configs/experiment.yaml")
OUTPUTS_DIR = Path("outputs")
MATRICES_PATH = OUTPUTS_DIR / "matrices.json"
METRICS_PATH = OUTPUTS_DIR / "metrics.json"
SINGULAR_VALUES_CSV = OUTPUTS_DIR / "singular_values.csv"
RESULTS_MD_PATH = OUTPUTS_DIR / "results.md"
SPECTRUM_SVG_PATH = OUTPUTS_DIR / "figures" / "spectrum.svg"


def _load_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}


def run_generate() -> None:
    cfg = _load_config()
    datasets = generate_dataset(cfg)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    MATRICES_PATH.write_text(json.dumps(datasets, indent=2), encoding="utf-8")


def run_benchmark() -> None:
    datasets: dict[str, list[list[float]]] = json.loads(
        MATRICES_PATH.read_text(encoding="utf-8")
    )
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {"datasets": {}}
    spectra: dict[str, list[float]] = {}
    csv_rows: list[dict[str, Any]] = []

    for name, matrix in datasets.items():
        u, singular_values, v = thin_svd(matrix)
        spectra[name] = singular_values
        full_norm = frobenius_norm(matrix)
        full_recon = reconstruct_rank_k(u, singular_values, v, len(singular_values))
        full_error = frobenius_norm(mat_diff(matrix, full_recon))

        s_max = singular_values[0] if singular_values else 0.0
        s_min = singular_values[-1] if singular_values else 0.0
        cond = (s_max / s_min) if s_min > 1e-15 else math.inf

        total_energy = sum(s * s for s in singular_values) or 1.0
        rank_errors: list[dict[str, float | int]] = []
        cum_energy = 0.0
        for idx, sigma in enumerate(singular_values, start=1):
            cum_energy += sigma * sigma
            approx = reconstruct_rank_k(u, singular_values, v, idx)
            emp_err = frobenius_norm(mat_diff(matrix, approx))
            theory_err = math.sqrt(sum(s * s for s in singular_values[idx:]))
            rel_err = emp_err / full_norm if full_norm > 0 else 0.0
            rank_errors.append(
                {
                    "rank": idx,
                    "empirical_frobenius_error": round(emp_err, 10),
                    "eckart_young_error": round(theory_err, 10),
                    "relative_error": round(rel_err, 8),
                    "explained_energy": round(cum_energy / total_energy, 8),
                }
            )
            csv_rows.append(
                {
                    "dataset": name,
                    "index": idx,
                    "singular_value": f"{sigma:.10e}",
                    "explained_energy": f"{cum_energy / total_energy:.8f}",
                    "relative_frobenius_error": f"{rel_err:.8f}",
                }
            )

        summary["datasets"][name] = {
            "shape": [len(matrix), len(matrix[0])],
            "frobenius_norm": round(full_norm, 8),
            "full_reconstruction_error": full_error,
            "condition_number": cond if math.isfinite(cond) else None,
            "largest_singular_value": round(s_max, 8),
            "smallest_singular_value": s_min,
            "rank_k_curve": rank_errors,
        }

    METRICS_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with SINGULAR_VALUES_CSV.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "dataset",
                "index",
                "singular_value",
                "explained_energy",
                "relative_frobenius_error",
            ],
        )
        writer.writeheader()
        writer.writerows(csv_rows)

    SPECTRUM_SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SPECTRUM_SVG_PATH.write_text(render_spectrum_svg(spectra), encoding="utf-8")

    md_lines = [
        "| Dataset | Shape | $\\|A\\|_F$ | $\\sigma_1$ | $\\kappa(A)$ | Reconstruction Error |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for name, info in summary["datasets"].items():
        cond = info["condition_number"]
        cond_str = f"{cond:.2e}" if cond is not None else "$\\infty$"
        shape = f"{info['shape'][0]}x{info['shape'][1]}"
        md_lines.append(
            f"| `{name}` | {shape} | {info['frobenius_norm']:.4f} | "
            f"{info['largest_singular_value']:.4f} | {cond_str} | "
            f"{info['full_reconstruction_error']:.2e} |"
        )
    md_lines.extend(
        [
            "",
            "### Rank-3 Approximation Verification (Eckart-Young-Mirsky)",
            "",
            "| Dataset | Empirical $\\|A - A_3\\|_F$ | Theoretical $\\sqrt{\\sum_{i>3}\\sigma_i^2}$ | Explained Energy |",
            "|---|---:|---:|---:|",
        ]
    )
    for name, info in summary["datasets"].items():
        curve = info["rank_k_curve"]
        r3 = curve[2] if len(curve) >= 3 else curve[-1]
        md_lines.append(
            f"| `{name}` | {r3['empirical_frobenius_error']:.6f} | "
            f"{r3['eckart_young_error']:.6f} | {r3['explained_energy'] * 100:.2f}% |"
        )
    RESULTS_MD_PATH.write_text("\n".join(md_lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    cmd = args[0] if args else "benchmark"
    if cmd == "generate":
        run_generate()
        return 0
    if cmd == "benchmark":
        run_benchmark()
        return 0
    print(f"Unknown stage command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
