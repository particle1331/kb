"""Pure-Python SVG chart generator for singular value spectra."""

from __future__ import annotations

import math
from typing import Mapping, Sequence

_PALETTE = {
    "low_rank_noisy": "#2563eb",
    "geometric_decay": "#059669",
    "hilbert": "#dc2626",
}
_LABELS = {
    "low_rank_noisy": "Low-rank + noise (r=3)",
    "geometric_decay": "Geometric decay",
    "hilbert": "Hilbert (ill-conditioned)",
}


def render_spectrum_svg(
    spectra: Mapping[str, Sequence[float]],
    *,
    width: int = 720,
    height: int = 380,
) -> str:
    """Render a clean log10-scale SVG plot of normalized singular values."""
    pad_left, pad_right, pad_top, pad_bottom = 72, 28, 46, 56
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    max_len = max((len(vals) for vals in spectra.values()), default=1)
    min_log, max_log = -8.0, 0.25

    def sx(idx_1based: int) -> float:
        if max_len <= 1:
            return pad_left + plot_w / 2.0
        return pad_left + ((idx_1based - 1) / (max_len - 1)) * plot_w

    def sy(log_val: float) -> float:
        clamped = max(min_log, min(max_log, log_val))
        frac = (clamped - min_log) / (max_log - min_log)
        return pad_top + plot_h * (1.0 - frac)

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" style="max-width:100%;height:auto;font-family:system-ui,-apple-system,sans-serif;">',
        f'  <rect width="{width}" height="{height}" fill="#ffffff" rx="8"/>',
        f'  <text x="{pad_left}" y="28" font-size="16" font-weight="600" fill="#0f172a">'
        "Normalized Singular Value Spectrum (log10 scale)</text>",
    ]

    # Horizontal gridlines and y-axis ticks (10^0 down to 10^-8)
    for exp in range(0, -9, -2):
        y = sy(float(exp))
        lines.append(
            f'  <line x1="{pad_left}" y1="{y:.1f}" x2="{width - pad_right}" y2="{y:.1f}" '
            'stroke="#e2e8f0" stroke-width="1"/>'
        )
        lines.append(
            f'  <text x="{pad_left - 10}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-size="11" fill="#475569">1e{exp}</text>'
        )

    # Vertical ticks for singular value index
    for idx in range(1, max_len + 1):
        x = sx(idx)
        lines.append(
            f'  <line x1="{x:.1f}" y1="{pad_top + plot_h}" x2="{x:.1f}" '
            f'y2="{pad_top + plot_h + 5}" stroke="#64748b" stroke-width="1"/>'
        )
        lines.append(
            f'  <text x="{x:.1f}" y="{pad_top + plot_h + 20}" text-anchor="middle" '
            f'font-size="11" fill="#475569">{idx}</text>'
        )

    # Axes frame
    lines.append(
        f'  <rect x="{pad_left}" y="{pad_top}" width="{plot_w}" height="{plot_h}" '
        'fill="none" stroke="#94a3b8" stroke-width="1.2"/>'
    )
    lines.append(
        f'  <text x="{pad_left + plot_w / 2:.1f}" y="{height - 12}" text-anchor="middle" '
        'font-size="12" fill="#334155">Singular Value Index (k)</text>'
    )
    lines.append(
        f'  <text x="18" y="{pad_top + plot_h / 2:.1f}" text-anchor="middle" font-size="12" '
        f'fill="#334155" transform="rotate(-90 18 {pad_top + plot_h / 2:.1f})">'
        "Normalized sigma_k / sigma_1</text>"
    )

    # Plot curves
    legend_x = width - pad_right - 210
    legend_y = pad_top + 14
    for series_idx, (name, vals) in enumerate(spectra.items()):
        if not vals:
            continue
        s0 = vals[0] if vals[0] > 0 else 1.0
        color = _PALETTE.get(name, "#475569")
        label = _LABELS.get(name, name)
        pts: list[tuple[float, float]] = []
        for idx, sigma in enumerate(vals, start=1):
            ratio = max(sigma / s0, 1e-12)
            pts.append((sx(idx), sy(math.log10(ratio))))

        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        lines.append(
            f'  <polyline fill="none" stroke="{color}" stroke-width="2.4" points="{poly}"/>'
        )
        for x, y in pts:
            lines.append(
                f'  <circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{color}" '
                'stroke="#ffffff" stroke-width="1"/>'
            )

        ly = legend_y + series_idx * 20
        lines.append(
            f'  <line x1="{legend_x}" y1="{ly}" x2="{legend_x + 18}" y2="{ly}" '
            f'stroke="{color}" stroke-width="2.6"/>'
        )
        lines.append(
            f'  <text x="{legend_x + 24}" y="{ly + 4}" font-size="11.5" fill="#1e293b">{label}</text>'
        )

    lines.append("</svg>\n")
    return "\n".join(lines)
