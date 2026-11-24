"""`sc-lab`: fetch histories, replay strategies over market phases, print the comparison."""

from __future__ import annotations

import argparse
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean, median
from typing import Any

from sc_research import http, universe

from . import data, world
from .backtest import Lens, run
from .candidates import BY_SLOT, SLOTS
from .policy import BASELINE, VARIANTS, Policy

_real: Lens | None = None  # per worker process


def job(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """All strategies and variants over one phase. They share the phase's metrics cache."""
    global _real
    if spec["kind"] == "real":
        _real = _real or Lens(world.load_real(*map(Path, spec["paths"])))
        lens = _real
        start, end = world.window(lens.world, *(spec.get("window") or world.PHASES[spec["phase"]]))
        if spec.get("sample"):  # a random part of the universe: how much hangs on a few names
            isins = sorted(lens.world.securities)
            lens = lens.subset(sorted(random.Random(spec["sample"]).sample(isins, round(len(isins) * spec["share"]))))
    else:
        lens = Lens(world.synthetic(spec["phase"], spec["seed"]))
        start, end = lens.world.start, len(lens.world.days) - 1
    rows = []
    for variant, params in spec["variants"].items():
        for strategy in spec["strategies"]:
            policy = Policy(strategy, **params.get(strategy, {}))
            result = run(lens, policy, start, end, budget=params.get("budget", policy.budget), sell_delay=spec["sell_delay"], limits=params.get("limits"), park=params.get("park"), compound=params.get("compound", False), slippage_pct=params.get("slippage_pct", 0.0))
            rows.append({"kind": spec["kind"], "phase": spec["phase"], "window": spec.get("window"), "seed": spec.get("seed"), "sample": spec.get("sample"), "strategy": strategy, "variant": variant, **result})
    return rows


def matrix(
    *, scenarios: list[str], phases: list[str], seeds: list[int], variants: dict[str, dict[str, Any]], strategies: list[str], sell_delay: int, real_paths: list[Path], workers: int | None = None,
    samples: int = 0, share: float = 0.7, sample_phase: str = "two_decades_2005_25",
) -> list[dict[str, Any]]:  # fmt: skip
    """`variants` maps a name to `{strategy: parameters}`; optional entries "limits" (overrides the executor limits), "budget" (instead of the template's), "park", "compound" and "slippage_pct" (see `run`)."""
    common = {"variants": variants, "strategies": strategies, "sell_delay": sell_delay}
    specs = [{"kind": "synthetic", "phase": s, "seed": seed, **common} for s in scenarios for seed in seeds]
    paths = [str(p) for p in real_paths]
    specs += [{"kind": "real", "phase": p, "paths": paths, **common} for p in phases]
    # `samples` replays of `sample_phase`, each on a random `share` of the universe.
    specs += [{"kind": "real", "phase": sample_phase, "paths": paths, "sample": k, "share": share, **common} for k in range(1, samples + 1)]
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


def pivot(rows: list[dict[str, Any]]) -> str:
    """Markdown: one line per phase and variant, one column per strategy, as return % / maximum drawdown %."""
    strategies = list(dict.fromkeys(r["strategy"] for r in rows))
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["phase"], row["variant"]), []).append(row)
    several = len({variant for _, variant in groups}) > 1

    def pair(g: list[dict[str, Any]], a: str, b: str) -> str:
        g = [r for r in g if r.get(a) is not None]
        return f"{fmean(r[a] for r in g):+.0f} / {fmean(r[b] for r in g):.0f}" if g else "–"

    out = ["| phase | index | S&P 500 | MSCI World | " + " | ".join(strategies) + " |", "|---|---:|---:|---:|" + "---:|" * len(strategies)]
    for (phase, variant), g in groups.items():
        held = [pair(g[:1] if g[0]["kind"] == "real" else g, f"{k}_pct", f"{k}_drawdown_pct") for k in ("benchmark", "sp500", "msci_world")]
        cells = []
        for s in strategies:
            mine = [r for r in g if r["strategy"] == s]
            cells.append("–" if not any(r["buys"] for r in mine) else pair(mine, "return_pct", "max_drawdown_pct"))
        out.append(f"| {phase}{f' ({variant})' if several else ''} | " + " | ".join(held + cells) + " |")
    return "\n".join(out)


def calendar(rows: list[dict[str, Any]]) -> str:
    """Markdown per real phase and variant: calendar years as lines, what was held instead and the strategies as columns."""
    out: list[str] = []
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        if row["kind"] == "real" and any(row["yearly_pct"].values()):
            groups.setdefault((row["phase"], row["variant"]), []).append(row)
    for (phase, variant), g in groups.items():
        held = {"index": g[0]["benchmark_yearly_pct"], "S&P 500": g[0].get("sp500_yearly_pct"), "MSCI World": g[0].get("msci_world_yearly_pct")}
        played = {r["strategy"]: r["yearly_pct"] for r in g if r["buys"]}
        columns = {**{k: v for k, v in held.items() if v}, **played}
        years = sorted(g[0]["yearly_pct"])
        if len(played) > 1:  # equal budgets, set level again every January
            columns["together"] = {y: fmean(c[y] for c in played.values()) for y in years}
        out += [f"{phase} ({variant}), % per calendar year:", "", "| year | " + " | ".join(columns) + " |", "|---|" + "---:|" * len(columns)]
        out += [f"| {year} | " + " | ".join(f"{c[year]:+.0f}" if year in c else "–" for c in columns.values()) + " |" for year in years]
        out.append("| **worst year** | " + " | ".join(f"{min(c.values()):+.0f}" for c in columns.values()) + " |")
        out.append("| **% a year** | " + " | ".join(f"{_compound([c[y] for y in years if y in c]):.1f}" for c in columns.values()) + " |")
        out.append("| **years below zero** | " + " | ".join(str(sum(v < 0 for v in c.values())) for c in columns.values()) + " |")
        if held["S&P 500"]:
            ahead = [sum(c[y] > held["S&P 500"][y] for y in years if y in c and y in held["S&P 500"]) for c in columns.values()]
            out.append(f"| **years ahead of the S&P 500** (of {len(years)}) | " + " | ".join("–" if name == "S&P 500" else str(n) for name, n in zip(columns, ahead)) + " |")
        out.append("")
    return "\n".join(out).rstrip()


TUNE, CHECK = "tune_2005_15", "check_2016_25"


def _cagr(total_pct: float, days: int) -> float:
    return ((1 + total_pct / 100) ** (252 / days) - 1) * 100


def leaderboard(rows: list[dict[str, Any]]) -> str:
    """Markdown ranking of a tournament, best first by the tuning window. Everything right of it was not used to rank."""
    by: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by.setdefault(row["variant"], []).append(row)

    def line(name: str, g: list[dict[str, Any]]) -> tuple[float, str]:
        whole = {r["phase"]: r for r in g if r["kind"] == "real" and not r["sample"]}
        drawn = [r for r in g if r["sample"]]
        made_up = [r for r in g if r["kind"] == "synthetic"]
        cells = [f"{whole[p]['cagr_pct']:.1f} / {whole[p]['max_drawdown_pct']:.0f}" if p in whole else "–" for p in (TUNE, CHECK)]
        if drawn:
            rates = sorted(r["cagr_pct"] for r in drawn)
            cells += [
                f"{median(rates):.1f}",
                f"{rates[0]:.1f}",
                f"{sum(r['return_pct'] > r['sp500_pct'] for r in drawn)}/{len(drawn)}" if all("sp500_pct" in r for r in drawn) else "–",
                f"{sum(r['return_pct'] > r['benchmark_pct'] for r in drawn)}/{len(drawn)}",
                f"{median(r['max_drawdown_pct'] for r in drawn):.0f}",
                f"{median(r['sharpe'] for r in drawn):.2f}",
            ]
        else:
            cells += ["–"] * 6
        cells += [f"{fmean(r['return_pct'] for r in made_up):.1f}", f"{fmean(r['edge_pct'] for r in made_up):.1f}"] if made_up else ["–", "–"]
        return (whole[TUNE]["cagr_pct"] if TUNE in whole else 0.0), f"| {name} | " + " | ".join(cells) + " |"

    out = [
        "| algorithm | 2005–15 % p.a. / drawdown | 2016–25 % p.a. / drawdown | samples: median % p.a. | worst % p.a. | beat S&P 500 | beat index | median drawdown | median Sharpe | synthetic return % | synthetic edge % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    out += [text for _, text in sorted((line(name, g) for name, g in by.items()), reverse=True)]
    any_row = {r["phase"]: r for r in rows if r["kind"] == "real" and not r["sample"]}
    for label, key in (("*hold the index*", "benchmark"), ("*hold the S&P 500*", "sp500"), ("*hold the MSCI World*", "msci_world")):
        cells = [f"{_cagr(any_row[p][key + '_pct'], any_row[p]['days']):.1f} / {any_row[p][key + '_drawdown_pct']:.0f}" if p in any_row and any_row[p].get(key + "_pct") is not None else "–" for p in (TUNE, CHECK)]
        out.append(f"| {label} | " + " | ".join(cells + ["–"] * 8) + " |")
    return "\n".join(out)


CONTROL = "control_random_hold"
SCOREBOARD = ["leaders_12m", "leaders_diverse_40", "flee_world", "flee_world_diverse_40", CONTROL, "control_random_rotate", "dip_20d"]


def scoreboard(by_universe: dict[str, list[dict[str, Any]]]) -> str:
    """Markdown: candidates as lines, universes as columns, from the sampled replays of each universe.

    A cell is median % a year / median drawdown / median Sharpe and, in brackets, in how many
    samples the candidate beat the index of the universe. The last columns count the universes
    in which it is ahead of the random control, by return and by Sharpe. Best first by those
    two counts, then by the mean Sharpe over the universes.
    """

    def stats(rows: list[dict[str, Any]], name: str) -> tuple[float, float, float, int, int] | None:
        g = [r for r in rows if r["variant"] == name and r["sample"]]
        if not g:
            return None
        return median(r["cagr_pct"] for r in g), median(r["max_drawdown_pct"] for r in g), median(r["sharpe"] for r in g), sum(r["return_pct"] > r["benchmark_pct"] for r in g), len(g)

    names = list(dict.fromkeys(r["variant"] for rows in by_universe.values() for r in rows))
    out = ["| rule | " + " | ".join(by_universe) + " | more return than the control in | more return per risk in |", "|---|" + "---:|" * (len(by_universe) + 2)]
    lines = []
    for name in names:
        cells, sharpes, more, better, of = [], [], 0, 0, 0
        for rows in by_universe.values():
            mine, control = stats(rows, name), stats(rows, CONTROL)
            cells.append("–" if not mine else f"{mine[0]:.1f} / {mine[1]:.0f} / {mine[2]:.2f} ({mine[3]}/{mine[4]})")
            if mine:
                sharpes.append(mine[2])
            if mine and control:
                more, better, of = more + (mine[0] > control[0]), better + (mine[2] > control[2]), of + 1
        tail = ["–", "–"] if name == CONTROL or not of else [f"{more} of {of}", f"{better} of {of}"]
        rank = (-1, -1, 0.0) if name == CONTROL else (better, more, fmean(sharpes) if sharpes else 0.0)
        lines.append((rank, f"| {name} | " + " | ".join(cells + tail) + " |"))
    return "\n".join(out + [text for _, text in sorted(lines, key=lambda line: line[0], reverse=True)])


DRAW = "draw "


def monkeys(by_universe: dict[str, list[dict[str, Any]]]) -> str:
    """Markdown: where each candidate stands among many draws of a random control, per universe.

    The first line is the draws: median % a year (5th to 95th percentile) / median Sharpe.
    A candidate's cell is % a year / Sharpe and, in brackets, how many of the draws it beat
    by return and by Sharpe. The last lines are the yardsticks bought once and held: the
    equal-weight index of the universe, the S&P 500 and the MSCI World, % a year and the draws
    they beat. They are fully invested from the first day, whatever the account of the draws.
    """
    names = list(dict.fromkeys(r["variant"] for rows in by_universe.values() for r in rows if not r["variant"].startswith(DRAW)))
    yardsticks = {"benchmark_pct": "index of the universe, held", "sp500_pct": "S&P 500, held", "msci_world_pct": "MSCI World, held"}
    lines: dict[str, list[str]] = {name: [] for name in ["random draws", *names, *yardsticks.values()]}
    for rows in by_universe.values():
        draws = [r for r in rows if r["variant"].startswith(DRAW)]
        cagr, n = sorted(r["cagr_pct"] for r in draws), len(draws)
        lines["random draws"].append(f"{median(cagr):.1f} ({cagr[n // 20]:.1f} to {cagr[-1 - n // 20]:.1f}) / {median(r['sharpe'] for r in draws):.2f}")
        for name in names:
            r = next((r for r in rows if r["variant"] == name), None)
            lines[name].append("–" if not r else f"{r['cagr_pct']:.1f} / {r['sharpe']:.2f} ({sum(r['cagr_pct'] > d['cagr_pct'] for d in draws)}, {sum(r['sharpe'] > d['sharpe'] for d in draws)} of {n})")
        for key, label in yardsticks.items():
            total = draws[0].get(key)
            held = None if total is None else _cagr(total, draws[0]["days"])
            lines[label].append("–" if held is None else f"{held:.1f} ({sum(held > d['cagr_pct'] for d in draws)} of {n})")
    out = ["| rule | " + " | ".join(by_universe) + " |", "|---|" + "---:|" * len(by_universe)]
    return "\n".join(out + [f"| {name} | " + " | ".join(cells) + " |" for name, cells in lines.items() if set(cells) != {"–"}])


def starts(by_start: dict[str, dict[str, list[dict[str, Any]]]]) -> str:
    """Markdown: one line per start and rule, universes as columns; a cell is the draws beaten by return, by Sharpe.

    For rules whose result hangs on the day they begin: the same replay from several starts.
    """
    universes = list(next(iter(by_start.values())))
    out = ["| start | rule | " + " | ".join(universes) + " |", "|---|---|" + "---:|" * len(universes)]
    for start, by_universe in by_start.items():
        names = list(dict.fromkeys(r["variant"] for rows in by_universe.values() for r in rows if not r["variant"].startswith(DRAW)))
        for name in names:
            cells = []
            for rows in by_universe.values():
                draws = [r for r in rows if r["variant"].startswith(DRAW)]
                r = next((r for r in rows if r["variant"] == name), None)
                cells.append("–" if not r else f"{sum(r['cagr_pct'] > d['cagr_pct'] for d in draws)}, {sum(r['sharpe'] > d['sharpe'] for d in draws)}")
            out.append(f"| {start if name == names[0] else ''} | {name} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def _compound(returns: list[float]) -> float:
    """% a year of a list of yearly returns in %."""
    total = 1.0
    for r in returns:
        total *= 1 + r / 100
    return (total ** (1 / len(returns)) - 1) * 100 if returns and total > 0 else -100.0


def walk_forward(rows: list[dict[str, Any]], lookbacks: list[int]) -> str:
    """Markdown: per year the candidate with the best record over the years before, and what following it earned.

    Switching is free here and each candidate's year is the year of its own running
    portfolio, so this flatters the follower a little.
    """
    yearly = {r["variant"]: r["yearly_pct"] for r in rows}
    index = rows[0]["benchmark_yearly_pct"]
    years = sorted(index)
    first = max(lookbacks)
    judged = years[first:]
    out = ["| year | " + " | ".join(f"best of the last {n} years | its year %" for n in lookbacks) + " | median candidate % | index % |", "|---|" + "---|---:|" * len(lookbacks) + "---:|---:|"]
    followed: dict[int, list[float]] = {n: [] for n in lookbacks}
    for i, year in enumerate(judged, start=first):
        cells = []
        for n in lookbacks:
            pick = max(yearly, key=lambda name: _compound([yearly[name][y] for y in years[i - n : i]]))
            followed[n].append(yearly[pick][year])
            cells += [pick, f"{yearly[pick][year]:.1f}"]
        out.append(f"| {year} | " + " | ".join(cells) + f" | {median(y[year] for y in yearly.values()):.1f} | {index[year]:.1f} |")
    fixed = sorted((_compound([y[year] for year in judged]) for y in yearly.values()), reverse=True)
    out += ["", f"Over {judged[0]}–{judged[-1]}, % a year:", ""]
    for n in lookbacks:
        rate = _compound(followed[n])
        out.append(f"- following the best of the last {n} years: {rate:.1f} (would be rank {1 + sum(f > rate for f in fixed)} of {len(fixed)} among the candidates held throughout)")
    out.append(f"- candidates held throughout: best {fixed[0]:.1f}, median {median(fixed):.1f}, worst {fixed[-1]:.1f}")
    out.append(f"- the index of the universe: {_compound([index[y] for y in judged]):.1f}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sc-lab", description="Replay the investment strategies against market phases. No broker involved.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="full daily histories with dividends (Yahoo Finance, EUR, USD listings converted), plus S&P 500 and MSCI World in EUR")
    f.add_argument("--universe", nargs="+", default=["dax40", "eurostoxx50"])
    f.add_argument("--etf", nargs="+", help="instead of --universe: the holdings of these Xtrackers ETFs (ISIN), for an index that is no strategy universe; e.g. LU0846194776, MSCI EMU")
    f.add_argument("--name", default="real", help="file name of this universe in the lab's data directory; use it with --data")
    f.add_argument("--sample", type=int, help="fetch only this many securities, drawn at random with a fixed seed")
    f.add_argument("--exclude", nargs="+", default=[], help="fetched universes whose securities are left out: a second sample without overlap")
    f.add_argument("--fundamentals", action="store_true", help="add the annual reports of the last four years to the universe --name (already fetched)")
    f.add_argument("--members", choices=list(data.MEMBERS), help="add to the universe --name (already fetched, stocks of this index) the day each joined the index, from Wikipedia's list: rules then buy a stock only once it was a member")
    f.add_argument("--departed", action="store_true", help="add to the universe --name (already fetched, S&P 500 stocks) the companies that left the index since 2011, as far as their prices still exist; they can be bought only while they were members")
    f.add_argument("--prices", type=Path, help="prices file of `sc-research prices sync`, saves symbol lookups")
    r = sub.add_parser("run", help="replay; prints a markdown table")
    r.add_argument("--scenarios", nargs="*", default=list(world.SCENARIOS), help="synthetic scenarios")
    r.add_argument("--phases", nargs="*", default=None, help="real phases (default: all, if histories were fetched)")
    r.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    r.add_argument("--variants", nargs="+", default=["v5"], help=f"of {sorted(VARIANTS)}, or names from --variants-file")
    r.add_argument("--variants-file", type=Path, help='JSON {"name": {"strategy": {parameter: value}}} to try parameters')
    r.add_argument("--strategies", nargs="+", default=list(BASELINE), choices=list(BASELINE))
    r.add_argument("--sell-delay", type=int, default=1, help="trading days the owner takes to approve a sell")
    r.add_argument("--out", type=Path, help="write every row as JSON")
    r.add_argument("--pivot", action="store_true", help="compact table: strategies as columns, return / drawdown")
    r.add_argument("--yearly", action="store_true", help="real phases by calendar year, against the index, the S&P 500 and the MSCI World")
    r.add_argument("--data", nargs="+", default=["real"], help="fetched universes to replay together (see fetch --name)")
    t = sub.add_parser("tournament", help="algorithms against each other: tuning window, check window, random parts of the universe, synthetic worlds")
    t.add_argument("--slot", default="momentum-trend", choices=SLOTS, help="strategy whose rules the candidates vary")
    t.add_argument("--only", nargs="+", help="names to run (default: all)")
    t.add_argument("--candidates-file", type=Path, help='JSON {"name": {parameter: value}} added to the built-in candidates')
    t.add_argument("--samples", type=int, default=8, help="replays of 2005-2025 on random parts of the universe")
    t.add_argument("--share", type=float, default=0.7, help="part of the universe in each sample")
    t.add_argument("--seeds", type=int, nargs="*", default=[4, 5, 6], help="seeds of the synthetic worlds")
    t.add_argument("--sell-delay", type=int, default=1, help="trading days the owner takes to approve a sell")
    t.add_argument("--positions", type=int, help="size orders so the budget holds this many positions (shipped limits: 8)")
    t.add_argument("--slippage", type=float, default=0.0, help="percent lost on every fill, buys and sells")
    t.add_argument("--fixed-budget", action="store_true", help="budget and limits as shipped instead of growing with the account")
    t.add_argument("--reinvest", action="store_true", help="the budget grows with the account, the order limits stay: the setting reinvest_profits")
    t.add_argument("--out", type=Path, help="write every row as JSON")
    t.add_argument("--data", nargs="+", default=["real"], help="fetched universes to replay together (see fetch --name)")
    b = sub.add_parser("scoreboard", help="the same candidates on several universes, each against the random control of its universe")
    b.add_argument("--data", nargs="+", default=["real"], help="fetched universes, replayed one by one (see fetch --name)")
    b.add_argument("--slot", default="momentum-trend", choices=SLOTS)
    b.add_argument("--only", nargs="+", default=SCOREBOARD, help="candidates (the random control is always added)")
    b.add_argument("--samples", type=int, default=12, help="replays of 2005-2025 on random parts of each universe")
    b.add_argument("--share", type=float, default=0.7)
    b.add_argument("--phase", default="two_decades_2005_25", choices=list(world.PHASES), help="the stretch that is replayed on each sample")
    b.add_argument("--out", type=Path, help="write every row as JSON")
    m = sub.add_parser("monkeys", help="where the candidates stand among many draws of a random control: is the edge more than luck?")
    m.add_argument("--data", nargs="+", default=["real"], help="fetched universes, replayed one by one (see fetch --name)")
    m.add_argument("--slot", default="momentum-trend", choices=SLOTS, help="strategy of the candidates; the draws are always random stocks, held")
    m.add_argument("--only", nargs="+", help="candidates to place (default: all of the slot that do not pick at random)")
    m.add_argument("--control", default=CONTROL, help="the candidate that is drawn again and again; its rank must be random")
    m.add_argument("--draws", type=int, default=50)
    m.add_argument("--account", default="growing", choices=["growing", "reinvest", "fixed"], help="budget and limits grow with the account; the budget only (reinvest_profits); or both fixed, as shipped")
    m.add_argument("--limits", nargs="+", default=[], metavar="KEY=EUR", help="executor limits other than shipped, e.g. max_order_eur=500 max_day_eur=1000 max_week_eur=3000")
    m.add_argument("--buys", type=int, help="buys per run for the candidates (shipped: 2 for momentum, else 1); the executor's max_orders_per_day caps it, see --limits")
    m.add_argument("--park", help='where idle cash rests, draws included: "index" or a benchmark, e.g. msci_world')
    m.add_argument("--phase", default="two_decades_2005_25", choices=list(world.PHASES))
    m.add_argument("--window", nargs=2, metavar=("FROM", "TO"), help="instead of --phase: any stretch, e.g. 2011-01-01 2025-12-31; for rules whose result hangs on the day they start")
    m.add_argument("--starts", type=int, nargs="+", metavar="YEAR", help="instead of --phase: the replay begun on 1 January of each of these years and run to the end of 2025, one line per start and rule")
    m.add_argument("--workers", type=int, help="parallel replays (default: one per processor); every worker loads the universe, so a large one on a small machine wants fewer")
    m.add_argument("--stretches", type=int, nargs="+", metavar="YEAR", help="instead of --phase: stretches that do not overlap, each from 1 January of a year to the day before the next (the last to the end of 2025), with the draws made afresh in each")
    m.add_argument("--out", type=Path, help="write every row as JSON")
    w = sub.add_parser("walkforward", help="each year, follow the candidate that did best over the years before: is choosing by replay worth anything?")
    w.add_argument("--slot", default="momentum-trend", choices=SLOTS)
    w.add_argument("--lookback", type=int, nargs="+", default=[3, 5], help="years of track record to choose by")
    w.add_argument("--data", nargs="+", default=["real"], help="fetched universes to replay together (see fetch --name)")
    w.add_argument("--out", type=Path, help="write every row as JSON")
    args = parser.parse_args(argv)

    if args.cmd == "fetch" and args.members:
        url, parse = data.MEMBERS[args.members]
        print(json.dumps(data.add_members(data.default_path(args.name), parse(http.request(url).decode("utf-8"))), indent=1))
        return 0
    if args.cmd == "fetch" and args.departed:
        print(json.dumps(data.fetch_departed(data.default_path(args.name), data.sp500_changes(http.request(data.SP500_CHANGES_URL).decode("utf-8"))), indent=1))
        return 0
    if args.cmd == "fetch" and args.fundamentals:
        print(json.dumps(data.fetch_fundamentals(data.default_path(args.name)), indent=1))
        return 0
    if args.cmd == "fetch":
        known = json.loads(args.prices.read_text(encoding="utf-8"))["items"] if args.prices else None
        if args.etf:
            isins = list(dict.fromkeys(item["isin"] for etf in args.etf for item in universe.parse_constituents(http.request(universe.SOURCE_URL.format(etf)))))
        else:
            isins = list(dict.fromkeys(i for name in args.universe for i in universe.isins(name)))
        for name in args.exclude:
            taken = json.loads(data.default_path(name).read_text(encoding="utf-8"))["items"]
            isins = [i for i in isins if i not in taken]
        if args.sample:
            isins = random.Random(1).sample(isins, min(args.sample, len(isins)))
        result = data.fetch(isins, data.default_path(args.name), known=known)
        print(json.dumps({**result, **data.fetch_benchmarks()}, indent=1))
        return 0
    real_paths = [data.default_path(name) for name in args.data]
    have = all(p.exists() for p in real_paths)
    if args.cmd == "scoreboard":
        if not have:
            parser.error("scoreboard needs fetched histories: run `sc-lab fetch` first")
        known = BY_SLOT[args.slot]
        chosen = list(dict.fromkeys([*args.only, CONTROL])) if args.slot == "momentum-trend" else args.only
        variants = {name: {"compound": True, args.slot: known[name]} for name in chosen}
        by_universe = {
            name: matrix(scenarios=[], phases=[], seeds=[], variants=variants, strategies=[args.slot], sell_delay=1, real_paths=[path], samples=args.samples, share=args.share, sample_phase=args.phase)
            for name, path in zip(args.data, real_paths)
        }
        if args.out:
            args.out.write_text(json.dumps(by_universe, indent=1), encoding="utf-8")
        print(scoreboard(by_universe))
        return 0
    if args.cmd == "monkeys":
        if not have:
            parser.error("monkeys needs fetched histories: run `sc-lab fetch` first")
        known = BY_SLOT["momentum-trend"]
        if known[args.control]["rank"] != "random":
            parser.error(f"{args.control} does not pick at random")
        mine = BY_SLOT[args.slot]
        more = {"max_buys": args.buys} if args.buys else {}
        variants = {name: (args.slot, {**mine[name], **more}) for name in args.only or [n for n, p in mine.items() if p.get("rank") != "random"]}
        account = {"compound": {"growing": True, "reinvest": "budget", "fixed": False}[args.account], "park": args.park, "limits": {k: float(v) for k, v in (item.split("=") for item in args.limits)}}
        variants |= {f"{DRAW}{k}": ("momentum-trend", {**known[args.control], "draw": k}) for k in range(1, args.draws + 1)}
        labels = [str(year) for year in args.starts or []]
        windows = [[f"{year}-01-01", "2025-12-31"] for year in args.starts] if args.starts else [args.window]
        if args.stretches:
            ends = [year - 1 for year in args.stretches[1:]] + [2025]
            labels = [f"{a}-{b}" for a, b in zip(args.stretches, ends)]
            windows = [[f"{a}-01-01", f"{b}-12-31"] for a, b in zip(args.stretches, ends)]
        by_universe = {}
        for name, path in zip(args.data, real_paths):  # one replay per job; a pool per universe, each worker loads it once
            specs = [{"kind": "real", "phase": args.phase, "window": window, "paths": [str(path)], "variants": {v: {**account, slot: p}}, "strategies": [slot], "sell_delay": 1} for window in windows for v, (slot, p) in variants.items()]
            with ProcessPoolExecutor(args.workers) as pool:
                by_universe[name] = [row for rows in pool.map(job, specs) for row in rows]
        if args.out:
            args.out.write_text(json.dumps(by_universe, indent=1), encoding="utf-8")
        if labels:
            print(starts({label: {name: [r for r in rows if r["window"] == window] for name, rows in by_universe.items()} for label, window in zip(labels, windows)}))
        else:
            print(monkeys(by_universe))
        return 0
    if args.cmd == "walkforward":
        if not have:
            parser.error("walkforward needs fetched histories: run `sc-lab fetch` first")
        variants = {name: {"compound": True, args.slot: params} for name, params in BY_SLOT[args.slot].items()}
        rows = matrix(scenarios=[], phases=["two_decades_2005_25"], seeds=[], variants=variants, strategies=[args.slot], sell_delay=1, real_paths=real_paths)
        if args.out:
            args.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print(walk_forward(rows, args.lookback))
        return 0
    if args.cmd == "tournament":
        known = {**BY_SLOT[args.slot], **(json.loads(args.candidates_file.read_text(encoding="utf-8")) if args.candidates_file else {})}
        # Order size as a share of the 2,000 EUR budget; the shipped 250 EUR makes eight positions.
        limits = {"max_order_eur": 2000 / args.positions} if args.positions else None
        growth = "budget" if args.reinvest else not args.fixed_budget
        variants = {name: {"compound": growth, "slippage_pct": args.slippage, "limits": limits, args.slot: known[name]} for name in args.only or known}
        rows = matrix(
            scenarios=list(world.SCENARIOS) if args.seeds else [], phases=[TUNE, CHECK] if have else [], seeds=args.seeds, variants=variants,
            strategies=[args.slot], sell_delay=args.sell_delay, real_paths=real_paths, samples=args.samples if have else 0, share=args.share,
        )  # fmt: skip
        if args.out:
            args.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print(leaderboard(rows))
        return 0
    phases = args.phases if args.phases is not None else list(world.PHASES) if have else []
    known = {**VARIANTS, **(json.loads(args.variants_file.read_text(encoding="utf-8")) if args.variants_file else {})}
    variants = {name: known[name] for name in args.variants}
    rows = matrix(scenarios=args.scenarios, phases=phases, seeds=args.seeds, variants=variants, strategies=args.strategies, sell_delay=args.sell_delay, real_paths=real_paths)
    if args.out:
        args.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(calendar(rows) if args.yearly else pivot(rows) if args.pivot else table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
