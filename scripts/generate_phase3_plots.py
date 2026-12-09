"""Generate crisp SVG plots from Phase 3 benchmark & scalability CSV outputs."""

from __future__ import annotations

import csv
import html
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = ROOT / "experiments"
FIG_DIR = ROOT / "docs" / "figures"

COLORS = {
    "greedy": "#10b981",
    "genetic_algorithm": "#38bdf8",
    "random_search": "#f59e0b",
}
LABELS = {
    "greedy": "Greedy Optimization",
    "genetic_algorithm": "Genetic Algorithm",
    "random_search": "Random Search",
}


def _read_csv(path: Path) -> List[dict]:
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def render_fitness_vs_evaluations_svg(cp_rows: List[dict], out_path: Path) -> None:
    categories = [
        ("overall", "All 30 Topologies (N=150 paired runs/method)"),
        ("campus", "Campus Category (10 topologies × 5 seeds)"),
        ("enterprise", "Enterprise Category (10 topologies × 5 seeds)"),
        ("datacenter", "Data-Center Category (10 topologies × 5 seeds)"),
    ]
    width, height = 980, 680
    panel_w, panel_h = 430, 260
    pad_l, pad_r, pad_t, pad_b = 58, 20, 36, 42

    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#0b1120"/>',
        '<text x="490" y="30" fill="#e2e8f0" font-family="Segoe UI, sans-serif" font-size="18" font-weight="bold" text-anchor="middle">'
        'Best-So-Far Feasible Fitness vs. Fitness Evaluation Checkpoints</text>',
    ]

    # Legend
    lx = 220
    for m in ["greedy", "genetic_algorithm", "random_search"]:
        parts.append(f'<line x1="{lx}" y1="54" x2="{lx + 24}" y2="54" stroke="{COLORS[m]}" stroke-width="3"/>')
        parts.append(f'<circle cx="{lx + 12}" cy="54" r="4" fill="{COLORS[m]}"/>')
        parts.append(f'<text x="{lx + 32}" y="58" fill="#cbd5e1" font-family="Segoe UI, sans-serif" font-size="12">{LABELS[m]}</text>')
        lx += 200

    x_ticks = [10, 20, 40, 60, 80, 100]

    for idx, (cat, title) in enumerate(categories):
        col = idx % 2
        row = idx // 2
        ox = 35 + col * 475
        oy = 76 + row * 295

        parts.append(f'<rect x="{ox}" y="{oy}" width="{panel_w}" height="{panel_h}" rx="8" fill="#10182b" stroke="#1e2c4a"/>')
        parts.append(f'<text x="{ox + panel_w/2}" y="{oy + 22}" fill="#38bdf8" font-family="Segoe UI, sans-serif" font-size="13" font-weight="600" text-anchor="middle">{html.escape(title)}</text>')

        pw = panel_w - pad_l - pad_r
        ph = panel_h - pad_t - pad_b
        gx0 = ox + pad_l
        gy0 = oy + pad_t

        # Grid & Y axis (0.0 to 1.0)
        for yv in [0.0, 0.25, 0.5, 0.75, 1.0]:
            py = gy0 + ph * (1.0 - yv)
            parts.append(f'<line x1="{gx0}" y1="{py:.1f}" x2="{gx0 + pw}" y2="{py:.1f}" stroke="#1e2c4a" stroke-dasharray="3,3"/>')
            parts.append(f'<text x="{gx0 - 8}" y="{py + 4:.1f}" fill="#94a3b8" font-family="Consolas, monospace" font-size="10" text-anchor="end">{yv:.2f}</text>')

        for xv in x_ticks:
            px = gx0 + pw * (xv / 100.0)
            parts.append(f'<line x1="{px:.1f}" y1="{gy0}" x2="{px:.1f}" y2="{gy0 + ph}" stroke="#1e2c4a" stroke-dasharray="3,3"/>')
            parts.append(f'<text x="{px:.1f}" y="{gy0 + ph + 16}" fill="#94a3b8" font-family="Consolas, monospace" font-size="10" text-anchor="middle">{xv}</text>')

        parts.append(f'<text x="{gx0 + pw/2}" y="{oy + panel_h - 8}" fill="#94a3b8" font-family="Segoe UI, sans-serif" font-size="11" text-anchor="middle">Fitness Evaluations</text>')

        for m in ["random_search", "genetic_algorithm", "greedy"]:
            pts: List[Tuple[float, float]] = []
            for xv in x_ticks:
                match = next(
                    (
                        r for r in cp_rows
                        if r["category"] == cat and r["method"] == m and int(r["checkpoint_evals"]) == xv
                    ),
                    None,
                )
                if match:
                    val = float(match["mean_best_feasible_fitness"])
                    px = gx0 + pw * (xv / 100.0)
                    py = gy0 + ph * (1.0 - max(0.0, min(1.0, val)))
                    pts.append((px, py))
            if pts:
                d_str = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
                parts.append(f'<path d="{d_str}" fill="none" stroke="{COLORS[m]}" stroke-width="2.5"/>')
                for x, y in pts:
                    parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{COLORS[m]}"/>')

    parts.append("</svg>")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def render_scalability_svg(scale_rows: List[dict], out_path: Path) -> None:
    width, height = 940, 420
    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#0b1120"/>',
        '<text x="470" y="30" fill="#e2e8f0" font-family="Segoe UI, sans-serif" font-size="17" font-weight="bold" text-anchor="middle">'
        'Runtime &amp; Per-Evaluation Latency vs. Network Size (24 to 300 Nodes)</text>',
    ]

    panels = [
        ("ga_runtime_s", "Total GA Optimization Runtime (s)", 35, "#38bdf8", "s"),
        ("analysis_ms", "Full Graph Analysis Runtime (ms)", 485, "#f59e0b", "ms"),
    ]
    pw, ph = 350, 270
    pad_l, pad_t = 60, 45

    nodes_list = [int(r["nodes"]) for r in scale_rows]
    max_n = max(nodes_list)

    for key, title, ox, color, unit in panels:
        oy = 55
        parts.append(f'<rect x="{ox}" y="{oy}" width="420" height="340" rx="8" fill="#10182b" stroke="#1e2c4a"/>')
        parts.append(f'<text x="{ox + 210}" y="{oy + 24}" fill="#e2e8f0" font-family="Segoe UI, sans-serif" font-size="13" font-weight="600" text-anchor="middle">{html.escape(title)}</text>')

        gx0 = ox + pad_l
        gy0 = oy + pad_t
        vals = [float(r[key]) for r in scale_rows]
        max_v = max(vals) * 1.15 if vals else 1.0

        for frac in [0.0, 0.25, 0.5, 0.75, 1.0]:
            yv = max_v * frac
            py = gy0 + ph * (1.0 - frac)
            parts.append(f'<line x1="{gx0}" y1="{py:.1f}" x2="{gx0 + pw}" y2="{py:.1f}" stroke="#1e2c4a" stroke-dasharray="3,3"/>')
            parts.append(f'<text x="{gx0 - 8}" y="{py + 4:.1f}" fill="#94a3b8" font-family="Consolas, monospace" font-size="10" text-anchor="end">{yv:.1f}</text>')

        pts: List[Tuple[float, float, int, float]] = []
        for n, v in zip(nodes_list, vals):
            px = gx0 + pw * (n / max_n)
            py = gy0 + ph * (1.0 - (v / max_v))
            pts.append((px, py, n, v))
            parts.append(f'<text x="{px:.1f}" y="{gy0 + ph + 16}" fill="#94a3b8" font-family="Consolas, monospace" font-size="10" text-anchor="middle">{n}</text>')

        d_str = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)
        parts.append(f'<path d="{d_str}" fill="none" stroke="{color}" stroke-width="2.8"/>')
        for x, y, _n, v in pts:
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{color}"/>')
            parts.append(f'<text x="{x:.1f}" y="{y - 9:.1f}" fill="#e2e8f0" font-family="Consolas, monospace" font-size="10" text-anchor="middle">{v:.1f}{unit}</text>')

        parts.append(f'<text x="{gx0 + pw/2}" y="{oy + 328}" fill="#94a3b8" font-family="Segoe UI, sans-serif" font-size="11" text-anchor="middle">Node Count (N)</text>')

    parts.append("</svg>")
    out_path.write_text("\n".join(parts), encoding="utf-8")


def main() -> int:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    cp_rows = _read_csv(EXP_DIR / "phase3_checkpoint_summary.csv")
    render_fitness_vs_evaluations_svg(cp_rows, FIG_DIR / "fitness_vs_evaluations.svg")

    scale_rows = _read_csv(EXP_DIR / "phase3_scalability_results.csv")
    render_scalability_svg(scale_rows, FIG_DIR / "runtime_vs_network_size.svg")
    print(f"Generated SVG plots in {FIG_DIR}")
    return 0


if __name__ == "__main__":
    main()
