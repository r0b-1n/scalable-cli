"""MCP server exposing the research layer to AI agents (stdio transport).

Run: `python -m sc_research serve` (or `sc-research serve`). Requires the `mcp`
extra. Every tool is read-only towards the broker; `preview_trade` runs phase 1
of the CLI's two-phase trade flow and can never submit an order. `record_rating`
and `propose_trade` write to the local journal only.
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import strategies
from .journal import Journal
from .research import ALL_SECTIONS, DECIMAL_RE, Research, _check_isin, _result
from .sc import ScError

INSTRUCTIONS = """\
Research tools for a Scalable Capital broker account, backed by the official `sc` CLI plus public
sources (OpenFIGI, SEC EDGAR, ECB, GDELT, Cboe).

How to use the data:
- Every section carries status, source and fetched_at. status other than "ok" means the data is
  missing; say so instead of guessing or treating it as zero.
- derived=true sections are computed locally from the cited source (e.g. volatility from chart data).
- Prices can be stale: check quote_is_outdated and fetched_at.
- Fundamentals exist only for SEC registrants (US companies and foreign SEC filers).
- Chart technique (swings, Fibonacci, Elliott candidate) and gamma exposure are models computed from
  price and option data, not facts. Never present them as a forecast.

Execution rules (non-negotiable):
- These tools never place orders. preview_trade only runs phase 1 and returns the CLI's mandated
  ex-ante cost disclosure plus a confirmation id.
- record_rating and propose_trade only write to the local journal. A proposal is a suggestion that a
  separate, limit-checking process outside this server decides on; never say an order was placed.
- Present the whole disclosure to the human unchanged. Only the human may submit phase 2, in a
  separate step, outside this server.
"""

mcp = MCPServer("sc-research", instructions=INSTRUCTIONS)
_research: Research | None = None
_journal: Journal | None = None

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)
JOURNAL_WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)


def research() -> Research:
    global _research
    if _research is None:
        _research = Research()
    return _research


def journal() -> Journal:
    global _journal
    if _journal is None:
        _journal = Journal()
    return _journal


def _call(fn: Any, *args: Any, **kwargs: Any) -> Any:
    try:
        return fn(*args, **kwargs)
    except ScError as exc:
        hints = f" Hints: {'; '.join(exc.hints)}" if exc.hints else ""
        raise ToolError(f"sc {exc.code}: {exc.message}.{hints}") from exc
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(annotations=READ)
def get_portfolio_snapshot() -> dict[str, Any]:
    """Whole-account view: valuation and returns, cash and buying power, every position with weight
    and price vs. FIFO cost, concentration (top-1/top-5 weight, Herfindahl index, mix by security
    type), open orders, savings plans, watchlist, price alerts, overnight savings and the local trade
    controls that will constrain any order. Start here."""
    return _call(research().portfolio_snapshot)


DOSSIER_DESCRIPTION = (
    "Everything known about one security, each part with provenance: live quote and multi-period "
    "performance; 1y and max-history metrics (return, annualised volatility, max drawdown, distance "
    "from high/low, 20/50/200-calendar-day averages, RSI over 14 chart samples, CAGR); the account's position, transactions, savings plans "
    "and price alerts for it; Scalable news; identity (ticker, exchange via OpenFIGI); SEC fundamentals "
    "(TTM revenue, margins, growth, EPS, dividends, cash flow, balance sheet) with split-safe valuation multiples "
    "(P/E, P/S, FCF and dividend yield, FX-converted); recent SEC filings and insider-filing count; worldwide news (GDELT); "
    "ECB FX rates. Pass `sections` to limit the work; valid: " + ", ".join(ALL_SECTIONS)
)


@mcp.tool(annotations=READ, description=DOSSIER_DESCRIPTION)
def get_security_dossier(
    isin: str,
    sections: list[str] | None = None,
    news_locale: Literal["en_DE", "de_DE"] = "en_DE",
    news_days: int = 7,
) -> dict[str, Any]:
    return _call(research().security_dossier, isin, sections, news_locale=news_locale, news_days=max(1, min(news_days, 90)))


@mcp.tool(annotations=READ)
def scan_securities(
    universe: Literal["holdings", "watchlist", "custom"] = "holdings",
    isins: list[str] | None = None,
) -> dict[str, Any]:
    """Fast triage across many securities: price, quote freshness, Scalable performances and 1y
    metrics (return, volatility, distance from high, RSI, trend vs 50/200-day averages, max drawdown) for every
    holding, every watchlist entry, or a custom ISIN list (universe="custom" + isins). Use it to pick
    candidates, then get_security_dossier for depth."""
    r = research()
    if universe == "custom":
        if not isins:
            raise ToolError("universe='custom' needs a non-empty isins list")
        targets = isins
    else:
        targets = _call(r.universe, universe)
    if len(targets) > 100:
        raise ToolError("at most 100 securities per scan")
    return _call(r.scan, targets)


@mcp.tool(annotations=READ)
def get_technical_analysis(isin: str, timeframe: Literal["1y", "max"] = "max", swing_pct: float = 8.0) -> dict[str, Any]:
    """Chart technique for one security: 50- and 200-week averages (50/200 WMA) with distance in %,
    swing highs/lows (ZigZag pivots separated by moves of at least swing_pct), Fibonacci retracement
    levels of the latest swing and how much of it is retraced, and an Elliott wave candidate: the last
    six pivots read as a 5-wave impulse with the three hard rules checked. Wave counts are ambiguous;
    try another swing_pct before relying on one. Also writes an SVG chart for the human (chart_file).
    "max" is weekly history (needed for the 200-week average), "1y" is finer."""
    return _call(research().technical_analysis, isin, timeframe, swing_pct)


@mcp.tool(annotations=READ)
def get_gamma_exposure(isin: str) -> dict[str, Any]:
    """Dealer gamma exposure (GEX) from Cboe delayed option quotes, US-listed underlyings only: net
    GEX per strike within 20% of spot, call wall, put wall, approximate gamma flip, and a strike x
    expiry heatmap (also written as an SVG for the human, chart_file). Assumes dealers are long calls
    and short puts; positive net gamma tends to dampen moves, negative to amplify them. A model of
    positioning, not a measurement."""
    return _call(research().gamma_exposure, isin)


@mcp.tool(annotations=READ)
def list_strategies() -> list[dict[str, Any]]:
    """The investment strategies with playbook, universe, screening criteria, limits, approval mode,
    budget and what each has invested so far (from the journal, for the current paper/live target)."""
    j = journal()
    return [{**s, "invested_eur": j.invested(s["id"]), "positions": j.positions(s["id"])} for s in _call(strategies.load_all)]


@mcp.tool(annotations=READ)
def screen_universe(strategy_id: str, offset: int = 0, limit: int = 100) -> dict[str, Any]:
    """Screen a strategy's universe against its criteria (1y metrics: return, volatility, distance
    from high, drawdown, RSI, trend vs 50/200-day averages). Works in slices of at most 100
    securities: call again with next_offset until it is null. Securities with missing data never pass
    (counted in no_data). above_sma_200d_pct_of_scanned is market breadth: the share of the scanned
    securities above their 200-day average, whatever the criteria; below 50 the broad market is in
    a downtrend. Over several slices do not average the percentages: add up above_sma_200d_count
    and with_trend_data and divide. return_1y_pct_of_scanned maps every scanned ISIN with data to its 1-year return,
    whatever the criteria, for ranking the whole universe across slices. one_share_above_max_order
    lists the scanned securities of which a single share costs more than the strategy's
    max_order_eur: only whole shares can be ordered, so leave them out before you rank. Candidates
    then need get_security_dossier."""
    strategy = _call(strategies.load, strategy_id)
    r = research()
    targets = _call(r.universes, strategy["universe"])
    offset, limit = max(0, offset), max(1, min(limit, 100))
    result = _call(r.screen, targets[offset : offset + limit], strategy["criteria"], strategy["limits"]["max_order_eur"])
    end = offset + limit
    return {**result, "strategy_id": strategy_id, "universe_size": len(targets), "offset": offset, "next_offset": end if end < len(targets) else None}


@mcp.tool(annotations=READ)
def rank_universe(strategy_id: str) -> dict[str, Any]:
    """Rank a strategy's whole universe by 1-year return in one call, exactly: market breadth
    (above_sma_200d_pct, from counts over the whole universe), the leaders (the best fifth, rank 1 =
    highest return, with one_share_above_max_order marking what the strategy cannot buy), keep_rank
    (a position is among the better 60% while its rank is at most this) and the rank of every
    position of the strategy in `held` (rank null: not enough data). Use it instead of adding up
    the slices of screen_universe by hand. The first call of a run scans every security and can
    take a minute or two."""
    strategy = _call(strategies.load, strategy_id)
    r = research()
    targets = _call(r.universes, strategy["universe"])
    held = [p["isin"] for p in journal().positions(strategy_id)]
    return {**_call(r.rank, targets, held, max_share_eur=strategy["limits"]["max_order_eur"]), "strategy_id": strategy_id}


@mcp.tool(annotations=READ)
def get_journal(strategy_id: str | None = None, isin: str | None = None, limit: int = 20) -> dict[str, Any]:
    """Memory of earlier runs: past ratings with thesis and kill criteria, trade proposals with their
    status, executed orders, and (with strategy_id) the strategy's positions and recent runs. Read it
    before rating a security again or reviewing a position."""
    j, limit = journal(), max(1, min(limit, 100))
    out: dict[str, Any] = {
        "target": j.target,
        "ratings": j.ratings(isin=isin, strategy_id=strategy_id, limit=limit),
        "proposals": j.proposals(isin=isin, strategy_id=strategy_id, limit=limit),
        "orders": j.orders(isin=isin, strategy_id=strategy_id, limit=limit),
    }
    if strategy_id:
        out["positions"] = j.positions(strategy_id)
        out["runs"] = j.runs(strategy_id, limit=10)
    return out


@mcp.tool(annotations=READ)
def get_correlations(strategy_id: str, isin: str, also: list[str] | None = None) -> dict[str, Any]:
    """How closely a candidate has moved with what a strategy already holds: correlation of returns over
    the last six months with every position of the strategy, and with the ISINs in `also` (another
    candidate of this run). 1 = in step, 0 = unrelated, null = not enough common history. A candidate
    above 0.4 with a position adds little that the position does not already bring."""
    _call(strategies.load, strategy_id)
    held = [p["isin"] for p in journal().positions(strategy_id)]
    return _call(research().correlations, isin, [*held, *(also or [])])


@mcp.tool(annotations=READ)
def get_scorecard(strategy_id: str | None = None) -> dict[str, Any]:
    """How earlier decisions turned out: per strategy the gain of its executed orders against the same
    euros in an MSCI World ETF on the same days, and per score what the rated securities did since
    the rating (mean_return_pct, mean_vs_etf_pct, up_pct, mean_age_days). If high scores have not
    done better than low ones, be more careful with high scores. Few or recent ratings are noise."""
    from . import scorecard

    return _call(scorecard.report, research(), journal(), strategy_id)


@mcp.tool(annotations=JOURNAL_WRITE)
def record_rating(
    strategy_id: str,
    isin: str,
    score: Literal[1, 2, 3, 4, 5],
    confidence: float,
    horizon: str,
    thesis: str,
    kill_criteria: list[str],
    sources: list[str],
    run_id: int | None = None,
) -> dict[str, Any]:
    """Save a rating to the journal: score 1 (strong sell) to 5 (strong buy), confidence 0-1, the
    investment horizon, the thesis, the kill criteria that would invalidate it and the sources used
    (section names, URLs). The current price is stored with it for later review. Writes the local
    journal only."""
    _call(strategies.load, strategy_id)
    isin = _call(_check_isin, isin)
    quote = _result(research().quote(isin).get("data"))
    rating_id = _call(
        journal().add_rating,
        strategy_id=strategy_id,
        isin=isin,
        score=score,
        confidence=confidence,
        horizon=horizon,
        thesis=thesis,
        kill_criteria=kill_criteria,
        sources=sources,
        name=quote.get("name"),
        price=quote.get("quote_mid_price"),
        currency=quote.get("quote_currency"),
        run_id=run_id,
    )
    return {"rating_id": rating_id, "price": quote.get("quote_mid_price"), "currency": quote.get("quote_currency")}


def _share_in_eur(quote: dict[str, Any]) -> float | None:
    """Ask price of one share in EUR; None when the quote or the exchange rate is not available."""
    from .providers import ecb

    price, currency = quote.get("quote_ask_price") or quote.get("quote_mid_price"), quote.get("quote_currency") or "EUR"
    if not price:
        return None
    if currency == "EUR":
        return float(price)
    try:
        rates, _ = research()._fx([currency])
    except Exception:  # noqa: BLE001 - the check is a courtesy; the executor's preview decides
        return None
    return ecb.convert(float(price), currency, "EUR", rates)


@mcp.tool(annotations=JOURNAL_WRITE)
def propose_trade(
    strategy_id: str,
    side: Literal["buy", "sell"],
    isin: str,
    rationale: str,
    amount: str | None = None,
    shares: str | None = None,
    order_type: Literal["market", "limit", "stop", "stop-limit"] = "market",
    limit_price: str | None = None,
    stop_price: str | None = None,
    rating_id: int | None = None,
    run_id: int | None = None,
) -> dict[str, Any]:
    """Suggest a trade for a strategy. NO ORDER IS PLACED: the proposal is stored in the journal as
    "pending"; a separate process checks budget and limits and the account owner approves (every sell
    and anything outside the limits needs their approval). Buy needs exactly one of amount (EUR) or
    shares; sell needs shares. Only whole shares can be ordered, so an amount below the price of one
    share is refused. Only market orders can be executed so far; other order types are refused.
    One open proposal per strategy and security."""
    _call(strategies.load, strategy_id)
    isin = _call(_check_isin, isin)
    if order_type != "market":
        # The executor previews and submits market orders only; any other proposal could never be approved.
        raise ToolError(f"order_type {order_type!r} cannot be executed yet: propose a market order (the owner sees the price in the preview before approving)")
    for label, value in (("amount", amount), ("shares", shares), ("limit_price", limit_price), ("stop_price", stop_price)):
        if value is not None and not DECIMAL_RE.fullmatch(value):
            raise ToolError(f"{label} must be a positive decimal, got {value!r}")
    quote = _result(research().quote(isin).get("data"))
    if side == "buy" and amount is not None:
        one = _share_in_eur(quote)
        if one is not None and float(amount) < one:
            raise ToolError(f"{amount} EUR is less than one share ({one:.2f} EUR). Only whole shares can be ordered: this security cannot be bought with this amount.")
    proposal_id = _call(
        journal().add_proposal,
        strategy_id=strategy_id,
        side=side,
        isin=isin,
        rationale=rationale,
        amount=amount,
        shares=shares,
        order_type=order_type,
        limit_price=limit_price,
        stop_price=stop_price,
        name=quote.get("name"),
        rating_id=rating_id,
        run_id=run_id,
    )
    return {"proposal_id": proposal_id, "status": "pending", "order_placed": False}


@mcp.tool(annotations=READ)
def search_securities(query: str) -> dict[str, Any]:
    """Find tradable securities on Scalable by name, ticker, WKN or ISIN (`sc broker search`)."""
    query = query.strip()
    if not query or len(query) > 200:
        raise ToolError("query must be 1-200 characters")
    if query.startswith("-"):
        raise ToolError("query must not start with '-'")
    return _call(lambda: research()._sc_run(["broker", "search", query]))


@mcp.tool(annotations=READ)
def get_market_context() -> dict[str, Any]:
    """Macro backdrop from the ECB: euro reference FX rates (USD, GBP, CHF, JPY, CNY, with day
    change) and the key policy rates (deposit facility, main refinancing, marginal lending)."""
    return _call(research().market_context)


@mcp.tool(annotations=READ)
def search_global_news(query: str, days: int = 7, max_records: int = 25) -> dict[str, Any]:
    """Worldwide online news coverage via GDELT for any query (company, sector, theme, person).
    Wrap exact phrases in double quotes. GDELT allows about one request every 5 seconds."""
    if not query.strip() or len(query) > 300:
        raise ToolError("query must be 1-300 characters")
    return _call(research().news_global, query.strip(), max(1, min(days, 90)), max(1, min(max_records, 100)))


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=False, open_world_hint=True))
def preview_trade(
    side: Literal["buy", "sell"],
    isin: str,
    order_type: Literal["market", "limit", "stop", "stop-limit"] = "market",
    amount: str | None = None,
    shares: str | None = None,
    limit_price: str | None = None,
    stop_price: str | None = None,
    venue: str | None = None,
) -> dict[str, Any]:
    """Phase 1 of a trade: validates the order with the CLI and returns its mandated ex-ante cost
    disclosure, tradability, suitability and a short-lived confirmation id. NO ORDER IS PLACED.
    Buy needs exactly one of amount (EUR) or shares (whole); sell needs shares. Local trade controls
    apply. Present the full disclosure to the human; only they can submit phase 2, separately."""
    return _call(
        research().preview_trade,
        side,
        isin,
        amount=amount,
        shares=shares,
        order_type=order_type,
        limit_price=limit_price,
        stop_price=stop_price,
        venue=venue,
    )


@mcp.prompt()
def analyze_security(isin: str) -> str:
    """Structured, source-cited analysis of one security from the account holder's perspective."""
    return f"""Analyse the security {isin} for this account.

1. Call get_security_dossier(isin="{isin}") and get_portfolio_snapshot().
2. Report, citing the section and fetched_at for every figure:
   - Business and identity; data gaps (every section whose status is not "ok").
   - Price behaviour: 1y/max return, volatility, max drawdown, trend vs the 50/200-day averages, RSI
     (rsi_14_samples is computed per chart sample; mention median_sampling_days).
   - Fundamentals and valuation if available: growth, margins, cash flow, balance sheet, P/E, P/S, FCF yield.
   - News and filings: what changed recently, from Scalable news, GDELT and SEC filings.
   - Fit with the portfolio: current weight, concentration effect, savings plans, alerts.
3. Give a bull case, a bear case and the key risks, then a clearly labelled opinion with your confidence.
4. If you suggest a trade, call preview_trade and show its full disclosure. Never claim an order was
   placed: only the human can submit phase 2, separately.
Distinguish reported data from your own inference. Do not fill gaps with assumptions."""


@mcp.prompt()
def review_portfolio() -> str:
    """Portfolio health check: allocation, concentration, laggards and data-backed follow-ups."""
    return """Review this portfolio.

1. Call get_portfolio_snapshot() and scan_securities(universe="holdings"); optionally
   scan_securities(universe="watchlist") and get_market_context().
2. Report allocation and concentration (top-1/top-5 weight, Herfindahl index, security-type mix),
   cash and buying power, open orders, savings plans and the local trade controls in force.
3. Flag positions with notable drawdown, weak trend (below the 200-day average, vs_sma_200d_pct < 0),
   extreme rsi_14_samples (check median_sampling_days: it is per sample, not per trading day) or stale quotes,
   and call get_security_dossier for the two or three most relevant ones.
4. Propose concrete, prioritised follow-ups with reasoning and sources. Any trade idea goes through
   preview_trade and stays a proposal until the human submits phase 2 themselves.
Cite section and fetched_at for figures; say plainly where data is missing."""


@mcp.prompt()
def run_strategy(strategy_id: str) -> str:
    """One scheduled run of an investment strategy: screen, research, rate, review, propose."""
    return strategies.run_prompt(strategies.load(strategy_id))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
