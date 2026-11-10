"""`sc-lab`: fetch histories, replay strategies over market phases, print the comparison."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean
from typing import Any

from sc_research import universe

from . import data, world
from .backtest import Lens, run
from .policy import BASELINE, VARIANTS, Policy

_real: Lens | None = None  # per worker process


def job(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """All strategies and variants over one phase. They share the phase's metrics cache."""
    global _real
    if spec["kind"] == "real":
        _real = _real or Lens(world.load_real(Path(spec["path"])))
        lens = _real
        start, end = world.window(lens.world, *world.PHASES[spec["phase"]])
    else:
        lens = Lens(world.synthetic(spec["phase"], spec["seed"]))
        start, end = lens.world.start, len(lens.world.days) - 1
    rows = []
    for variant, params in spec["variants"].items():
        for strategy in spec["strategies"]:
            policy = Policy(strategy, **params.get(strategy, {}))
            result = run(lens, policy, start, end, budget=policy.budget, sell_delay=spec["sell_delay"], limits=params.get("limits"), park=params.get("park"), compound=params.get("compound", False))
            rows.append({"kind": spec["kind"], "phase": spec["phase"], "seed": spec.get("seed"), "strategy": strategy, "variant": variant, **result})
    return rows


def matrix(
    *, scenarios: list[str], phases: list[str], seeds: list[int], variants: dict[str, dict[str, Any]], strategies: list[str], sell_delay: int, real_path: Path, workers: int | None = None
) -> list[dict[str, Any]]:
    """`variants` maps a name to `{strategy: parameters}`; optional entries "limits" (overrides the executor limits), "park" and "compound" (see `run`)."""
    common = {"variants": variants, "strategies": strategies, "sell_delay": sell_delay}
    specs = [{"kind": "synthetic", "phase": s, "seed": seed, **common} for s in scenarios for seed in seeds]
    specs += [{"kind": "real", "phase": p, "path": str(real_path), **common} for p in phases]
    with ProcessPoolExecutor(workers) as pool:
        return [row for rows in pool.map(job, specs) for row in rows]


def table(rows: list[dict[str, Any]]) -> str:
    """Markdown: one line per phase, strategy and variant; synthetic phases averaged over their seeds."""
    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["kind"], row["phase"], row["strategy"], row["variant"]), []).append(row)
    out = [
        "| phase | strategy | variant | return % | max drawdown % | index % | index drawdown % | S&P 500 % | MSCI World % | exposure % | edge % | edge > 0 | buys | win % |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for (kind, phase, strategy, variant), g in groups.items():
        def mean(key: str) -> str:
            values = [r[key] for r in g if r.get(key) is not None]
            return f"{fmean(values):.1f}" if values else "–"

        label = phase if kind == "real" else f"{phase} ×{len(g)}"
        wins = f"{sum(r['edge_pct'] > 0 for r in g)}/{len(g)}"
        out.append(
            f"| {label} | {strategy} | {variant} | {mean('return_pct')} | {mean('max_drawdown_pct')} | {mean('benchmark_pct')} | {mean('benchmark_drawdown_pct')} | {mean('sp500_pct')} | {mean('msci_world_pct')} "
            f"| {mean('exposure_pct')} | {mean('edge_pct')} | {wins} | {mean('buys')} | {mean('win_rate_pct')} |"
        )
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sc-lab", description="Replay the investment strategies against market phases. No broker involved.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="full daily histories with dividends (Yahoo Finance, EUR listings), plus S&P 500 and MSCI World in EUR")
    f.add_argument("--universe", nargs="+", default=["dax40", "eurostoxx50"])
    f.add_argument("--prices", type=Path, help="prices file of `sc-research prices sync`, saves symbol lookups")
    r = sub.add_parser("run", help="replay; prints a markdown table")
    r.add_argument("--scenarios", nargs="*", default=list(world.SCENARIOS), help="synthetic scenarios")
    r.add_argument("--phases", nargs="*", default=None, help="real phases (default: all, if histories were fetched)")
    r.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    r.add_argument("--variants", nargs="+", default=["v3"], help=f"of {sorted(VARIANTS)}, or names from --variants-file")
    r.add_argument("--variants-file", type=Path, help='JSON {"name": {"strategy": {parameter: value}}} to try parameters')
    r.add_argument("--strategies", nargs="+", default=list(BASELINE), choices=list(BASELINE))
    r.add_argument("--sell-delay", type=int, default=1, help="trading days the owner takes to approve a sell")
    r.add_argument("--out", type=Path, help="write every row as JSON")
    args = parser.parse_args(argv)

    if args.cmd == "fetch":
        known = json.loads(args.prices.read_text(encoding="utf-8"))["items"] if args.prices else None
        result = data.fetch([i for name in args.universe for i in universe.isins(name)], known=known)
        print(json.dumps({**result, **data.fetch_benchmarks()}, indent=1))
        return 0
    real_path = data.default_path()
    phases = args.phases if args.phases is not None else list(world.PHASES) if real_path.exists() else []
    known = {**VARIANTS, **(json.loads(args.variants_file.read_text(encoding="utf-8")) if args.variants_file else {})}
    variants = {name: known[name] for name in args.variants}
    rows = matrix(scenarios=args.scenarios, phases=phases, seeds=args.seeds, variants=variants, strategies=args.strategies, sell_delay=args.sell_delay, real_path=real_path)
    if args.out:
        args.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
