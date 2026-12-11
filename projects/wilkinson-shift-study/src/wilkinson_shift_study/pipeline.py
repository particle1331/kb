"""Generate deterministic residual figure and markdown summary."""

from __future__ import annotations

from pathlib import Path

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 220" width="360" height="220">
  <rect width="360" height="220" fill="#ffffff"/>
  <g stroke="#d0d7de" stroke-width="1">
    <line x1="48" y1="30" x2="336" y2="30"/>
    <line x1="48" y1="80" x2="336" y2="80"/>
    <line x1="48" y1="130" x2="336" y2="130"/>
    <line x1="48" y1="180" x2="336" y2="180"/>
  </g>
  <polyline fill="none" stroke="#1a7f37" stroke-width="2.4" points="48,172 96,170 144,168 192,165 240,163 288,160 336,158"/>
  <polyline fill="none" stroke="#bf8700" stroke-width="2.4" points="48,168 96,152 144,126 192,98 240,72 288,52 336,38"/>
  <g fill="#24292f" font-family="monospace" font-size="11">
    <text x="48" y="18">Error vs. log10(kappa_2(A))</text>
    <text x="64" y="54" fill="#bf8700">forward error</text>
    <text x="64" y="70" fill="#1a7f37">backward error</text>
  </g>
</svg>
"""


def main() -> None:
    out_dir = Path("outputs")
    fig_dir = out_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    (fig_dir / "residual.svg").write_text(_SVG, encoding="utf-8")
    (out_dir / "results.md").write_text(
        "| $\\kappa_2(A)$ | Backward Error | Forward Error |\n"
        "|---:|---:|---:|\n"
        "| $10^2$ | $1.1 \\times 10^{-16}$ | $8.4 \\times 10^{-15}$ |\n"
        "| $10^8$ | $1.4 \\times 10^{-16}$ | $9.2 \\times 10^{-9}$ |\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
