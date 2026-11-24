"""Command line front-end: the same research products as JSON, for scripts and agents without MCP."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

from . import agent, prices, scenario, scorecard, strategies, universe
from .cache import NullCache
from .http import HttpError
from .journal import Journal, data_dir
from .research import ALL_SECTIONS, Research
from .sc import ScError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sc-research", description=__doc__)
    parser.add_argument("--no-cache", action="store_true", help="bypass the local cache")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("snapshot", help="whole-portfolio snapshot")
    d = sub.add_parser("dossier", help="research dossier for one security")
    d.add_argument("isin")
    d.add_argument("--sections", nargs="+", choices=ALL_SECTIONS)
    d.add_argument("--news-locale", default="en_DE", choices=["en_DE", "de_DE"])
    d.add_argument("--news-days", type=int, default=7)
    s = sub.add_parser("scan", help="triage many securities")
    s.add_argument("--universe", choices=[*universe.DYNAMIC, *universe.SOURCES], default="holdings")
    s.add_argument("--isin", action="append", dest="isins", help="custom ISINs (repeatable); overrides --universe")
    sub.add_parser("market", help="ECB FX and key rates")
    n = sub.add_parser("news", help="worldwide news via GDELT")
    n.add_argument("query")
    n.add_argument("--days", type=int, default=7)
    t = sub.add_parser("technicals", help="weekly averages, swings, Fibonacci, Elliott candidate + SVG chart")
    t.add_argument("isin")
    t.add_argument("--timeframe", default="max", choices=["1y", "max"])
    t.add_argument("--swing-pct", type=float, default=8.0)
    sub.add_parser("gamma", help="dealer gamma exposure + heatmap SVG (US-listed only)").add_argument("isin")
    sub.add_parser("serve", help="run the MCP server on stdio (needs the `mcp` extra)")
    u = sub.add_parser("universe", help="index universes (ISIN lists)")
    u.add_argument("action", choices=["list", "show", "build"])
    u.add_argument("names", nargs="*", help=f"{', '.join(universe.SOURCES)} (default: all)")
    st = sub.add_parser("strategy", help="investment strategies")
    st.add_argument("action", choices=["list", "show", "set", "due", "outdated", "adopt"], help="outdated: copies that differ from the shipped template; adopt <id>: take its playbook, criteria and schedule")
    st.add_argument("id", nargs="?")
    st.add_argument("patch", nargs="?", help='for set: JSON object of fields to change, e.g. \'{"enabled": true}\'')
    j = sub.add_parser("journal", help="read the research journal")
    j.add_argument("view", choices=["runs", "ratings", "proposals", "orders", "positions", "scorecard"], help="scorecard: gains against the reference ETF and ratings by score")
    j.add_argument("--strategy")
    j.add_argument("--isin")
    a = sub.add_parser("run", help="one headless agent run of a strategy (Claude Code CLI), or the log of a run")
    a.add_argument("action", choices=["start", "log"])
    a.add_argument("id", help="start: strategy id; log: run id")
    sub.add_parser("paths", help="where journal, strategies, charts and prices live")
    sn = sub.add_parser("scenario", help="play a what-if market through one real agent run on a throwaway mock and check its proposals (costs model usage)")
    sn.add_argument("action", choices=["list", "run"])
    sn.add_argument("name", nargs="?", help=f"one of: {', '.join(scenario.SCENARIOS)}")
    sn.add_argument("--keep", action="store_true", help="keep the throwaway environment (journal, run log, prices) for a look")
    p = sub.add_parser("prices", help="real daily closes for the paper-trading mock (--prices-file)")
    p.add_argument("action", choices=["sync", "what-if"], help="what-if: a copy of the prices file with a market that did not happen, for testing the agents")
    p.add_argument("--universe", action="append", choices=[*universe.DYNAMIC, *universe.SOURCES], help="repeatable; default: all")
    p.add_argument("--out", type=Path, help=f"default: <data dir>/{prices.default_path().name}; required for what-if")
    p.add_argument("--change", action="append", default=[], metavar="ISIN=PCT", help="what-if: where the last close ends, e.g. '*=-25' for every security, DE000BAY0017=-45 for one (repeatable)")
    p.add_argument("--days", type=int, default=45, help="what-if: the closes over which the change builds up")
    args = parser.parse_args(argv)

    if args.cmd == "serve":
        from .server import main as serve

        serve()
        return 0

    r = Research(cache=NullCache() if args.no_cache else None)
    try:
        result: Any
        if args.cmd == "snapshot":
            result = r.portfolio_snapshot()
        elif args.cmd == "dossier":
            result = r.security_dossier(args.isin, args.sections, news_locale=args.news_locale, news_days=args.news_days)
        elif args.cmd == "scan":
            result = r.scan(args.isins or r.universe(args.universe))
        elif args.cmd == "market":
            result = r.market_context()
        elif args.cmd == "technicals":
            result = r.technical_analysis(args.isin, args.timeframe, args.swing_pct)
        elif args.cmd == "gamma":
            result = r.gamma_exposure(args.isin)
        elif args.cmd == "universe":
            names = args.names or list(universe.SOURCES)
            if args.action == "build":
                result = [{k: v for k, v in universe.build(n).items() if k != "items"} for n in names]
            elif args.action == "show":
                result = [universe.load(n) for n in names]
            else:
                result = [{k: v for k, v in universe.load(n).items() if k != "items"} for n in names]
        elif args.cmd == "strategy":
            result = _strategy(args)
        elif args.cmd == "journal":
            result = scorecard.report(r, Journal(), args.strategy) if args.view == "scorecard" else _journal(args)
        elif args.cmd == "run":
            result = agent.run(args.id) if args.action == "start" else agent.read_log(int(args.id))
        elif args.cmd == "scenario":
            if args.action == "list":
                result = {name: spec["about"] for name, spec in scenario.SCENARIOS.items()}
            elif not args.name:
                raise ValueError("scenario run needs a name; see `sc-research scenario list`")
            else:
                result = scenario.run(args.name, keep=args.keep)
        elif args.cmd == "paths":
            result = {"data_dir": str(data_dir()), "prices_file": str(prices.default_path())}
        elif args.cmd == "prices" and args.action == "what-if":
            if not args.out or not args.change:
                raise ValueError("what-if needs --out and at least one --change ISIN=PCT")
            changes = {key: float(pct) for key, _, pct in (item.partition("=") for item in args.change)}
            result = prices.what_if(prices.default_path(), args.out, changes, args.days)
        elif args.cmd == "prices":
            result = prices.sync([*r.universes(args.universe or [*universe.SOURCES, *universe.DYNAMIC]), *prices.REFERENCE], args.out)
        else:
            result = r.news_global(args.query, args.days)
    except (ScError, HttpError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


def _strategy(args: argparse.Namespace) -> Any:
    if args.action == "list":
        return strategies.load_all()
    if args.action == "due":
        journal = Journal()
        last = {s["id"]: journal.runs(s["id"], limit=1) for s in strategies.load_all()}
        return strategies.due(dt.datetime.now().astimezone(), {k: dt.datetime.fromisoformat(v[0]["started_at"]) for k, v in last.items() if v})
    if args.action == "outdated":
        return strategies.behind_template()
    if not args.id:
        raise ValueError("strategy id required")
    if args.action == "adopt":
        return strategies.adopt_template(args.id)
    current = strategies.load(args.id)
    if args.action == "show":
        return current
    patch = json.loads(args.patch or "null")
    if not isinstance(patch, dict) or patch.get("id", args.id) != args.id:
        raise ValueError("set needs a JSON object; the id cannot be changed")
    return strategies.save({**current, **patch, "limits": {**current["limits"], **(patch.get("limits") or {})}})


def _journal(args: argparse.Namespace) -> Any:
    journal = Journal()
    if args.view == "positions":
        if not args.strategy:
            raise ValueError("positions needs --strategy")
        return journal.positions(args.strategy)
    if args.view == "runs":
        return journal.runs(args.strategy)
    return getattr(journal, args.view)(strategy_id=args.strategy, isin=args.isin)


if __name__ == "__main__":
    raise SystemExit(main())
