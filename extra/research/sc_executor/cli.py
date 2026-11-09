"""Approve, reject and execute the agents' trade proposals. Output is JSON."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from sc_research.http import HttpError
from sc_research.sc import ScError

from .executor import KILL, LIVE, LIVE_AUTO, Executor

SWITCH = {"kill": KILL, "live": LIVE, "live-auto": LIVE_AUTO}
LIVE_AUTO_NOTE = (
    "Automatic execution against the real broker is ON. The Scalable CLI asks for an explicit human "
    "confirmation between trade phase 1 and phase 2; whether unattended orders are allowed for your "
    "account is between you and Scalable Capital."
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sc-executor", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="target (paper/live), switches, proposal counts")
    ls = sub.add_parser("list", help="proposals, newest first")
    ls.add_argument("--status", action="append", help="filter (repeatable); default: open proposals")
    for name, text in (("show", "proposal with a fresh cost disclosure and limit check"), ("approve", "submit the order previewed by `show`"), ("reject", "decline a proposal"), ("resolve", "settle a submission with unknown outcome")):
        sub.add_parser(name, help=text).add_argument("id", type=int)
    sub.choices["approve"].add_argument("--confirm", required=True, metavar="CONFIRMATION_ID", help="the id printed by `show`")
    sub.choices["reject"].add_argument("--reason")
    outcome = sub.choices["resolve"].add_mutually_exclusive_group(required=True)
    outcome.add_argument("--order-id", help="the order exists at the broker under this id")
    outcome.add_argument("--not-placed", action="store_true", help="you checked: no order was created")
    sub.add_parser("run-once", help="check pending proposals; submit what `auto` strategies allow")
    for name, text in (("kill", "stop all execution"), ("live", "allow real-money orders (also needs strategy.live_enabled)"), ("live-auto", "allow `auto` strategies to submit to the real broker")):
        sub.add_parser(name, help=text).add_argument("state", choices=["on", "off"])
    args = parser.parse_args(argv)

    try:
        ex = Executor()
        result: Any
        if args.cmd == "status":
            result = ex.status()
        elif args.cmd == "list":
            result = ex.journal.proposals(statuses=tuple(args.status) if args.status else ("pending", "approved", "executing", "unknown"))
        elif args.cmd == "show":
            result = ex.show(args.id)
        elif args.cmd == "approve":
            result = ex.approve(args.id, args.confirm)
        elif args.cmd == "reject":
            result = ex.reject(args.id, args.reason)
        elif args.cmd == "resolve":
            result = ex.resolve(args.id, args.order_id)
        elif args.cmd == "run-once":
            result = ex.run_once()
        else:
            ex.journal.set_setting(SWITCH[args.cmd], args.state == "on")
            result = ex.status()
            if args.cmd == "live-auto" and args.state == "on":
                result["note"] = LIVE_AUTO_NOTE
    except (ScError, HttpError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
