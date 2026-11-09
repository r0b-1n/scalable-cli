"""Charts as plain SVG (no plotting library): price with overlays, and a gamma heatmap.

Files go to `<data dir>/charts/`; they are for the human (desktop app, browser).
"""

from __future__ import annotations

import datetime as dt
from html import escape
from pathlib import Path
from typing import Any

from .journal import data_dir

W, H, LEFT, RIGHT, TOP, BOTTOM = 960, 480, 60, 110, 30, 30
COLORS = ("#d97706", "#7c3aed", "#0891b2")
STYLE = '<style>text{font:11px sans-serif;fill:#334155}</style><rect width="100%" height="100%" fill="#fff"/>'

Points = list[tuple[dt.datetime, float]]


def save(name: str, svg: str) -> str:
    path = data_dir() / "charts" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg, encoding="utf-8")
    return str(path)


def price_chart(title: str, points: Points, overlays: dict[str, Points], levels: dict[str, float], pivots: list[dict[str, Any]]) -> str:
    """Price line, moving-average overlays, horizontal levels (Fibonacci) and labelled swing pivots."""
    t0, t1 = points[0][0].timestamp(), points[-1][0].timestamp()
    prices = [p for _, p in points] + list(levels.values())
    lo, hi = min(prices), max(prices)
    pad = (hi - lo) * 0.05 or 1
    lo, hi = lo - pad, hi + pad

    def x(t: dt.datetime) -> float:
        return LEFT + (t.timestamp() - t0) / ((t1 - t0) or 1) * (W - LEFT - RIGHT)

    def y(p: float) -> float:
        return TOP + (hi - p) / (hi - lo) * (H - TOP - BOTTOM)

    def line(pts: Points, color: str, width: float) -> str:
        path = " ".join(f"{x(t):.1f},{y(p):.1f}" for t, p in pts)
        return f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="{width}"/>'

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">{STYLE}', f'<text x="{LEFT}" y="18" style="font-weight:bold">{escape(title)}</text>']
    for i in range(5):  # price axis
        p = lo + (hi - lo) * i / 4
        out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y(p):.1f}" y2="{y(p):.1f}" stroke="#e2e8f0"/><text x="{LEFT - 6}" y="{y(p) + 4:.1f}" text-anchor="end">{p:.2f}</text>')
    for i in range(5):  # time axis
        t = points[0][0] + (points[-1][0] - points[0][0]) * i / 4
        out.append(f'<text x="{x(t):.1f}" y="{H - 8}" text-anchor="middle">{t:%Y-%m}</text>')
    for label, price in levels.items():
        out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y(price):.1f}" y2="{y(price):.1f}" stroke="#94a3b8" stroke-dasharray="4 3"/>')
        out.append(f'<text x="{W - RIGHT + 4}" y="{y(price) + 4:.1f}">{escape(label)} {price:.2f}</text>')
    out.append(line(points, "#0f172a", 1.4))
    for i, (label, pts) in enumerate(overlays.items()):
        if pts:
            out.append(line(pts, COLORS[i % len(COLORS)], 1.2))
            out.append(f'<text x="{LEFT + 8 + i * 90}" y="{TOP + 12}" style="fill:{COLORS[i % len(COLORS)]}">{escape(label)}</text>')
    for n, pivot in enumerate(pivots, 1):
        px, py = x(dt.datetime.fromisoformat(pivot["at"])), y(pivot["price"])
        dy = -8 if pivot["kind"] == "high" else 16
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="#dc2626"/><text x="{px:.1f}" y="{py + dy:.1f}" text-anchor="middle">{n}</text>')
    return "".join(out) + "</svg>"


def gamma_heatmap(title: str, gex: dict[str, Any]) -> str:
    """Net gamma exposure per strike (rows, high to low) and expiry (columns); green +, red -."""
    heat = gex["heatmap"]
    strikes, expiries, values = heat["strikes"][::-1], heat["expiries"], heat["net_gex"][::-1]
    peak = max((abs(v) for row in values for v in row), default=0) or 1
    cw, ch = (W - LEFT - 20) / len(expiries), min(18.0, (H * 2 - TOP - BOTTOM) / len(strikes))
    height = TOP + BOTTOM + ch * len(strikes)
    spot_row = min(range(len(strikes)), key=lambda i: abs(strikes[i] - gex["spot"]))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height:.0f}">{STYLE}', f'<text x="{LEFT}" y="18" style="font-weight:bold">{escape(title)}</text>']
    for c, expiry in enumerate(expiries):
        out.append(f'<text x="{LEFT + (c + 0.5) * cw:.1f}" y="{height - 10:.1f}" text-anchor="middle">{expiry}</text>')
    for r, strike in enumerate(strikes):
        top = TOP + r * ch
        weight = ' style="font-weight:bold"' if r == spot_row else ""
        out.append(f'<text x="{LEFT - 6}" y="{top + ch * 0.75:.1f}" text-anchor="end"{weight}>{strike:g}{" ◄" if r == spot_row else ""}</text>')
        for c, v in enumerate(values[r]):
            if v:
                color = "#16a34a" if v > 0 else "#dc2626"
                out.append(f'<rect x="{LEFT + c * cw:.1f}" y="{top:.1f}" width="{cw - 1:.1f}" height="{ch - 1:.1f}" fill="{color}" fill-opacity="{0.08 + 0.92 * abs(v) / peak:.2f}"><title>{strike:g} {expiries[c]}: {v:,}</title></rect>')
    return "".join(out) + "</svg>"
