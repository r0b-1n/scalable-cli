# sc-research: research data for AI agents

A data layer that gives AI agents a broad, current, **source-cited** view of a Scalable Capital
account and the securities in and around it, so they can analyse holdings and candidates. It
reads the account through the official `sc` CLI and enriches it with public sources.

It is delivered as an **MCP server** (for Claude Code, Claude Desktop or any MCP host) and as a
plain **JSON CLI** for scripts.

> **`sc_research` cannot place an order.** Its tools read data and write ratings and trade
> proposals to a local journal. `preview_trade` runs phase 1 of the CLI's two-phase trade flow
> and returns the mandated cost disclosure and a confirmation id; no tool can pass `--confirm`.
> Phase 2 lives in a separate program, [`sc-executor`](#agents-strategies-journal-execution),
> which an agent has no access to.

## What agents get

| Tool | Content | Sources |
|---|---|---|
| `get_portfolio_snapshot` | valuation and returns, cash and buying power, every position with weight and price vs FIFO, concentration (top-1/top-5, Herfindahl index, mix by type), open orders, savings plans, watchlist, price alerts, overnight savings, local trade controls | `sc` |
| `get_security_dossier` | quote and performances; 1y metrics (return, realised volatility, max drawdown, distance from high/low, 20/50/200-calendar-day averages, RSI over 14 chart samples) and long-term max-history metrics (return, CAGR, volatility, drawdown); position, transactions, savings plans, alerts; Scalable news; identity; SEC fundamentals (TTM revenue, gross/operating/net margin, growth, EPS, dividends, cash flow, FCF, cash, debt, equity, shares) with split-safe valuation (P/E, P/S, FCF yield, dividend yield, FX-converted); where SEC EDGAR has nothing (most European companies, or no `SEC_USER_AGENT`), annual reports of about four years with ratios of the latest year and its caveats instead; recent filings and insider-filing count; worldwide news; FX | `sc`, OpenFIGI, SEC EDGAR, Yahoo Finance, ECB, GDELT |
| `scan_securities` | fast triage of holdings, watchlist or a custom ISIN list: price, freshness, performances, 1y metrics | `sc` |
| `search_securities` | tradable securities by name, ticker, WKN or ISIN | `sc` |
| `get_market_context` | ECB reference FX rates and key policy rates | ECB |
| `search_global_news` | worldwide online news for any query | GDELT |
| `preview_trade` | phase-1 trade preview: disclosure, tradability, suitability, confirmation id. **No order.** | `sc` |
| `get_technical_analysis` | 50- and 200-week averages, swing points, Fibonacci retracements of the last swing, an Elliott-wave **candidate** with its rule check (not a forecast), and an SVG chart | `sc` |
| `get_gamma_exposure` | dealer gamma exposure by strike and expiry with a heatmap SVG. **US-listed only**, delayed data | CBOE |
| `list_strategies` | the owner's strategies: criteria, playbook, budget, limits | local |
| `screen_universe` | a strategy's universe against its criteria, paged; also the share of the slice above its 200-day average, the 1-year return of every scanned security for ranking, and the securities of which one share costs more than the strategy's order limit | `sc` |
| `rank_universe` | a strategy's whole universe ranked by 1-year return in one call: breadth, the best fifth, the rank below which a position is no longer among the better 60 %, and the rank of every position | `sc` |
| `get_journal` | earlier ratings, theses, proposals and positions for a strategy or ISIN | local |
| `get_correlations` | how closely a candidate has moved with a strategy's positions over six months | `sc` |
| `get_scorecard` | how earlier orders and ratings turned out, against an MSCI World ETF | local, `sc` |
| `record_rating` | saves a rating: score 1–5, confidence, horizon, thesis, kill criteria, sources | local |
| `propose_trade` | saves a trade proposal for the owner or `sc-executor` to decide; refuses a buy below the price of one share. **No order.** | local, `sc` |

Two MCP prompts set the working method: `analyze_security(isin)` and `review_portfolio()`.

### Provenance contract

Every section has the same shape, so an agent can see what is missing instead of guessing:

```json
{"source": "sec-edgar:companyfacts", "status": "ok", "fetched_at": "2026-11-02T23:23:00+00:00", "data": {}}
```

`status` is one of `ok`, `unavailable` (the source has no answer for this input, for example a
company that is not an SEC filer), `rate_limited` or `error` (with the CLI's error code where
there is one). Sections computed locally carry `"derived": true`. One failing source never
hides the others.

## Sources

| Source | Data | Key | Notes |
|---|---|---|---|
| Scalable via `sc` | account, quotes, charts, news, transactions | session (`sc login`) | the CLI's own rate limits apply |
| [OpenFIGI](https://www.openfigi.com/api) | ISIN to ticker, exchange, name | optional `OPENFIGI_API_KEY` | 25 requests/min without a key |
| Yahoo Finance (unofficial) | annual reports of about four years where SEC EDGAR has none (most European companies); daily closes for paper trading and the lab | none | no documented limits; can change or stop without notice |
| [SEC EDGAR](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) | XBRL fundamentals (us-gaap and ifrs-full), filings | **`SEC_USER_AGENT` required** | SEC fair access: name and contact address in the User-Agent; at most 10 requests/s |
| [ECB Data Portal](https://data.ecb.europa.eu/help/api/overview) | EUR reference FX, key rates | none | |
| [GDELT DOC 2.0](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) | worldwide news coverage | none | about one request every 5 seconds |

Fundamentals exist for SEC registrants: US companies (10-K/10-Q) and foreign filers (20-F/40-F,
often IFRS). The SEC registrant is found by ticker, and the company name must agree, so a ticker
collision (ALV is Allianz in Frankfurt and Autoliv on the SEC) never attaches another company's
numbers. If the ticker gives no match, an exact, unique company-name match is used instead. That
covers ADRs listed under another ticker: Novo Nordisk is NOVOB in Copenhagen and NVO on the SEC.
`matched_by` says which rule applied.

TTM figures are calculated as latest annual + current year-to-date − prior year-to-date. EPS TTM
is an additive approximation. Restated values replace earlier filings for the same period. Where
a company changed XBRL concepts over time, the concept with the most recent data is used. Facts
older than 550 days are flagged `stale` and left out of ratios and valuation.

More rules, because agents act on these numbers:

- All monetary metrics use one reporting currency; facts in other units are ignored.
- Ratios only combine facts with the same period end.
- Growth is `null` for a zero or negative base, because the sign would mislead.
- Valuation uses totals, which keeps it split-safe: market cap = price × cover-page shares (summed
  across share classes), P/E = market cap / TTM net income, dividend yield = dividends paid /
  market cap.
- Valuation is withheld, with a reason, in these cases: when the FX rate is missing or older than
  10 days, when the security is a US ISIN of a foreign filer (likely an ADR with an unknown
  ratio), and when shares outstanding are stale.
- `earnings_basis_age_days` and `price_source.quote_is_outdated` show how fresh the inputs are.

Chart series are not evenly spaced (about every 2–3 days for 1y, weekly for max). Averages are
therefore computed over calendar days, volatility comes from realised variance per year, and RSI
is labelled per sample (`rsi_14_samples`, with `median_sampling_days`).

## Setup

```bash
cd extra/research
python -m venv .venv
.venv/Scripts/pip install -e ".[mcp]"     # Windows; use .venv/bin/pip on macOS/Linux
```

The core (`snapshot`, `dossier`, `scan`, ...) uses only the standard library. The `mcp` extra is
needed only for the server.

Environment:

| Variable | Purpose |
|---|---|
| `SC_BIN` | path to `sc` if it is not on `PATH` |
| `SEC_USER_AGENT` | e.g. `"Jane Doe jane@example.com"`; without it fundamentals and filings are `unavailable` |
| `OPENFIGI_API_KEY` | optional, higher OpenFIGI limits |
| `SC_RESEARCH_CACHE_DIR` | cache location (default `%LOCALAPPDATA%\sc-research` or `~/.cache/sc-research`) |
| `SC_RESEARCH_DATA_DIR` | journal, strategies, charts, prices, run logs. `sc-research paths` prints where they are |
| `SC_CLAUDE_BIN` | path to the Claude Code CLI if `claude` is not on `PATH` (agent runs only) |
| `SC_MOCK`, `SC_CONFIG_DIR`, … | passed through to `sc`, e.g. to run against the local mock |

### Connect an MCP host

An MCP host starts the server as a subprocess that does **not** inherit your shell environment,
so pass what `sc` and the providers need explicitly. Claude Code (`.mcp.json` in a project, or
`claude mcp add`):

```json
{
  "mcpServers": {
    "sc-research": {
      "command": "D:/scalable-cli/extra/research/.venv/Scripts/python.exe",
      "args": ["-m", "sc_research", "serve"],
      "env": {
        "SC_BIN": "D:/scalable-cli/target/release/sc.exe",
        "SEC_USER_AGENT": "Jane Doe jane@example.com",
        "APPDATA": "C:/Users/<you>/AppData/Roaming",
        "LOCALAPPDATA": "C:/Users/<you>/AppData/Local"
      }
    }
  }
}
```

On Windows `sc` finds its config and session through `APPDATA`. Add `SC_MOCK=1` and
`SC_CONFIG_DIR` to point the whole stack at the [local mock](../mock/README.md).

### JSON CLI

```bash
python -m sc_research snapshot
python -m sc_research dossier US0378331005 --sections quote price_1y fundamentals
python -m sc_research scan --universe watchlist
python -m sc_research market
python -m sc_research news '"Novo Nordisk" obesity' --days 3
```

## Agents: strategies, journal, execution

```
claude -p ──MCP──▶ sc-research   reads data, writes ratings and proposals to the journal
sc-executor                      the only program that runs trade phase 2; checks every limit
journal (SQLite)                 ratings, proposals, decisions, orders, per-strategy positions
```

**Strategies** are JSON files in the data directory, created from the templates in
`strategies/` (quality-value, momentum-trend, momentum-defensive, momentum-hold, dividend, news-event). Each has a budget, limits
(defaults: 250 EUR per order, 500 EUR per day, 1,500 EUR per week, 2 orders per day, 10 %
portfolio weight per security), a universe (`dax40`, `eurostoxx50`, `sp500`, `nasdaq100`,
`holdings`, `watchlist`), a schedule, a playbook for the agent, and an approval mode.

```bash
sc-research strategy list
sc-research strategy set momentum-trend '{"enabled": true, "approval_mode": "manual"}'
sc-research run start momentum-trend      # one headless agent run; needs a logged-in `claude`
sc-research strategy set momentum-trend '{"reinvest_profits": true}'   # realised gains raise the budget, losses lower it; default false
sc-research strategy outdated             # copies whose playbook, criteria or schedule differ from the shipped template
sc-research strategy adopt momentum-trend # take those three from the template; switches, budget and limits stay
sc-research journal proposals
sc-research journal scorecard             # gains per strategy against the same euros in an MSCI World ETF; ratings by score
```

A run starts `claude -p` with WebSearch and WebFetch plus this MCP server and nothing else: no
shell, no file access. It costs Claude usage on every run.

**Execution** is `sc-executor`:

```bash
sc-executor status                  # target (paper/live), switches, proposal counts
sc-executor list
sc-executor show 12                 # fresh phase-1 preview, cost disclosure, limit check
sc-executor approve 12 --confirm scb1_...    # the id printed by `show`
sc-executor reject 12
sc-executor run-once                # submits what `auto` strategies allow
sc-executor kill on                 # stops all execution
```

- `manual`: every proposal waits for `show` and `approve`.
- `auto`: `run-once` submits buys that pass every check. Sells and anything outside a limit wait
  in the manual queue.
- Pending proposals expire after 72 hours.
- If a submission has no clear outcome, the proposal becomes `unknown`. It is never retried and
  gets no new preview. Check the broker and settle it with
  `sc-executor resolve 12 --order-id <id>` or `--not-placed`.

### Paper trading

Paper trading runs against the [local mock](../mock/README.md) with real daily closes. Journal
rows carry the target they were written for, so paper and real records never mix.

```bash
export SC_MOCK=1 SC_CONFIG_DIR=/tmp/sc-paper       # keep the paper session out of your real config
sc-research prices sync                            # daily closes from Yahoo Finance into <data dir>/prices.json
scalable-mock --prices-file <data dir>/prices.json --state-file <data dir>/mock-state.json &
sc login && sc broker context select
sc-research run start momentum-trend
sc-executor run-once
```

To see what the agents do in a market that did not happen, write a what-if copy of the prices
and give it a mock, config and data directory of its own:

```bash
sc-research prices what-if --out /tmp/crash/prices.json --change '*=-25' --change DE000BAY0017=-45 --days 45
```

`sc-research scenario list` names ready-made what-if markets with what the playbook calls for
in each; `sc-research scenario run <name>` builds a throwaway mock for one, runs the strategy's
agent once and says whether its proposals match. A run costs model usage like any agent run.

`prices sync` uses Yahoo Finance's unofficial, keyless endpoints. They can change or stop
without notice. Prices are EUR or USD only, and USD is converted at a fixed rate.

### Real money

Off by default, and only switchable in the terminal:

1. `sc-executor live on` and `"live_enabled": true` on the strategy allow orders against the
   real broker. With these two alone, every order still needs `show` and `approve`.
2. `sc-executor live-auto on` additionally lets `auto` strategies submit buys unattended.

The Scalable CLI asks for an explicit human confirmation between trade phase 1 and phase 2
(`forbid_automatic_phase_2_execution`). Step 2 does not do that. Whether unattended orders are
allowed for your account is between you and Scalable Capital; clarify it before you turn it on.

## Strategy lab

`sc-lab` replays the strategies' rules over synthetic and real market phases (crash, bear, bull,
sideways, rate shock, ...) against an index, the S&P 500 and the MSCI World, with the executor's
limits and fees. No broker is involved.

```bash
sc-lab fetch                       # once: histories for the European universes and the benchmarks
sc-lab run --pivot                 # the shipped playbooks, phase by phase
sc-lab run --phases two_decades_2005_25 --variants v5c --yearly   # year by year against the benchmarks
sc-lab tournament                  # rule variants against each other, with random controls and resamples
sc-lab walkforward                 # does following the recently best variant pay?
sc-lab scoreboard --data real us   # the same rules on several fetched universes
sc-lab monkeys --data real us      # a rule placed among 100 draws of random stocks: more than luck?
sc-lab monkeys --account fixed --starts 2011 2016   # the same on the budget as shipped, begun in several years
sc-lab fetch --universe sp500 --name spx            # a universe that is less kind to the rules: the whole S&P 500 ...
sc-lab fetch --members sp500 --name spx             # ... each stock buyable only from the day it joined the index (also: dax)
sc-lab fetch --departed --name spx                  # ... plus the companies that left since 2011, where prices still exist
```

What came out of it, in short (read the last sentence first): no strategy beats an ETF with the fixed budget; the momentum
templates keep up with reinvested profits, on a universe of today's index members that flatters
every result. Against 100 draws of eight random stocks from the same universe, momentum-trend
is ahead of most of them in both decades on four of five universes. The market exit of
momentum-defensive cuts the drawdown by a third to a half and paid off in 2005-2015; in
2016-2025, without a long fall, it earned less than most random draws. The dividend template
earns less than nearly every draw and offers a smaller drawdown instead. With the shipped
fixed budget the rotation of momentum-trend loses its edge, because what it sells waits in
cash; momentum-hold buys the same leaders and sells only 25 % below the purchase price, which
was ahead of most draws on that account in all five universes; quality-value can be
replayed for 20 months only; news-event has no evidence behind it. All of this is measured on
lists of today's index members. When a rule may buy a US stock only from the day it joined the
S&P 500 (`sc-lab fetch --members`), the return edge of the momentum templates disappears in two
of three US universes and they earn less than the S&P 500 there. With the companies that left
the index added as far as their prices survive (`sc-lab fetch --departed`), all three momentum
templates earn less than every random basket of eight S&P 500 stocks from 2011 on. The full account, what it changed in the
playbooks and what it cannot show: [LAB.md](LAB.md). What the strategies do with real ratings
and orders shows in `sc-research journal scorecard`.

## Caching

Responses are cached in SQLite with source-specific lifetimes: quotes 60 s, account data 60 s,
1y charts 1 h, Scalable news 15 min, GDELT 30 min, SEC filings 1 h, SEC fundamentals 12 h, FX 6 h,
FIGI mappings 30 days. Cache keys include the CLI target (`SC_MOCK`, `SC_GRAPHQL_URL`,
`SC_CONFIG_DIR`, ...), so mock and real data never mix. `--no-cache` bypasses the cache.

## Tests

```bash
.venv/Scripts/python -m unittest discover -s . -p "test_*.py" -t .
```

Offline and deterministic: provider parsers run against **real captured responses** (Apple
companyfacts and submissions from data.sec.gov, ECB CSV, OpenFIGI), and the composition runs
against `sc` output recorded from the local mock. The server tests drive the MCP server in-process.

Verified live in development: OpenFIGI, SEC `data.sec.gov`, ECB FX and key rates, and the server
over stdio against the mock backend (snapshot, watchlist scan, trade preview, market context).
**Not yet verified live:** a real GDELT article list. GDELT rate-limited the development IP
throughout, so only the rate-limit handling was observed live and the article parser follows
GDELT's documented format. Also not verified live: `www.sec.gov/files/company_tickers.json`,
which needs a real `SEC_USER_AGENT`.

## Roadmap and open decisions

This is the data foundation for agentic investing. Deliberately **not** decided without the
owner:

- **Unattended execution against the real broker.** The CLI forbids automatic phase-2 execution
  and requires the ex-ante disclosure to be presented to the client. `sc-executor live-auto`
  exists but is off, see [Real money](#real-money). Turning it on is a regulatory and product
  decision, not an implementation detail.
- **Paid or keyed data** (analyst estimates, ownership, intraday, European fundamentals, premium
  news): which vendors, at what cost, and under which licence terms. The provider layer
  (`sc_research/providers/`) is ready for more sources.
- **Sessions** expire after 24 h idle and 7 days at most, so scheduled runs (the
  [desktop app](../../desktop/README.md#agents) schedules them) need periodic human login.

Not built yet: a market-news and earnings-calendar provider (needs a free API key), European
fundamentals (ESEF filings), dividend and corporate-action calendars, and peer comparison
within a sector.

Never verified end to end: a full `claude -p` agent run, and `prices sync` over all four index
universes (about 650 securities).
