# Strategy lab: replays across market phases

`sc-lab` replays the four strategies day by day over market phases and compares them with an
equal-weight index of the same universe and with holding the S&P 500 or the MSCI World. It talks
to no broker and places no order.

```bash
sc-lab fetch                      # once: daily histories + dividends, S&P 500 and MSCI World in EUR (Yahoo Finance)
sc-lab run                        # all phases, shipped playbooks ("v3")
sc-lab run --variants v1 v2 v3 v3c --seeds 4 5 6 --out rows.json
sc-lab run --strategies momentum-trend --variants-file my.json --variants a b   # try parameters
```

## What is replayed, and what is not

- **Rules, not the model.** A language model cannot be replayed over thousands of days, and on
  real history it would know how things turned out. `sc_lab/policy.py` applies each playbook's
  screen and kill criteria mechanically. The results say whether the *rules* are sound. They say
  nothing about the agent's judgement on top of them.
- **Executor limits as shipped:** 250 EUR per order, 500 EUR a day, 1,500 EUR a week, two orders a
  day, whole shares, 0.99 EUR per order, a fixed budget per strategy. Decisions use data up to
  the previous close and fill at the next close. Sells wait one more day (the owner approves
  them by hand).
- **Synthetic worlds** (9 scenarios, 48 fictional companies, 8 sectors): prices, quarterly
  results, profit warnings, dividend cuts, rumours that fade, macro events. Fundamentals are
  published point in time. Trend persistence is calibrated to real data (rank correlation of
  12-1 month return with the next quarter: 0.045 synthetic, 0.049 real). These worlds encode
  assumptions: that quality and cheapness pay, and that confirmed earnings surprises drift. A
  strategy doing well there shows it harvests the assumed effect, not that the effect exists.
- **Real histories** (71 DAX 40 / EURO STOXX 50 names, 14 phases from 2000 to 2025, plus
  2005–2025 as a whole and split into 2005–2015 and 2016–2025). Limits:
  - **Today's index members only.** Companies that went bankrupt or were dropped are missing
    (Wirecard is not in the data), and companies that were promoted because they rose
    (Rheinmetall, argenx) are in it from the start. This flatters the index and every strategy,
    and it flatters momentum most: the replay may buy a future index member before it was one.
  - No historical fundamentals and no news archive. `quality-value` cannot be replayed.
    `dividend` uses payment history instead of cash-flow cover. `news-event` uses a one-day jump
    of 5 % against the market as a stand-in for "material news", which is a poor stand-in.
  - Prices from an unofficial source; unadjusted splits and unit errors are repaired heuristically.
- **Comparisons.** *Index*: all securities of the universe, equal weight, rebalanced daily,
  with dividends, no costs. *S&P 500*: total-return index in EUR, no fund costs, from December
  2003. *MSCI World*: an accumulating ETF in EUR from 2008; before that the price index, which
  leaves out about 2 % of dividends a year. All three are bought on the first day with the
  whole budget and held.
- **Edge** = return − average exposure × index return: what picking and timing added over holding
  the index with the same share of the budget invested.

## Results, shipped playbooks

Return % / maximum drawdown %. Synthetic phases are the mean of seeds 4–6, which were not used
for tuning. "Budget grows" lets budget and order limits grow with the account (`v3c`).

| phase | index | S&P 500 | MSCI World | momentum-trend | quality-value | dividend | news-event |
|---|---:|---:|---:|---:|---:|---:|---:|
| bull | +70 / -9 | – | – | +51 / -11 | +68 / -11 | +56 / -9 | +6 / -14 |
| bear | -35 / -47 | – | – | -23 / -32 | -16 / -30 | -12 / -24 | -1 / -6 |
| crash_v | +26 / -33 | – | – | +10 / -31 | +29 / -28 | +16 / -18 | +9 / -12 |
| sideways | +15 / -16 | – | – | +4 / -19 | +14 / -19 | +12 / -12 | +9 / -6 |
| bubble_burst | +5 / -45 | – | – | +20 / -37 | +11 / -37 | +10 / -32 | +21 / -7 |
| rate_shock | +1 / -26 | – | – | +1 / -22 | +1 / -25 | +3 / -13 | +4 / -13 |
| geo_shock | +22 / -22 | – | – | +11 / -23 | +20 / -23 | +19 / -21 | -12 / -20 |
| rotation | +21 / -9 | – | – | +6 / -15 | +31 / -11 | +25 / -10 | +13 / -8 |
| earnings_storm | +10 / -17 | – | – | +9 / -18 | +17 / -20 | +22 / -11 | +33 / -7 |
| dotcom_bust_2000_03 | -27 / -45 | – | – | -35 / -39 | – | -23 / -30 | -59 / -65 |
| bull_2003_07 | +251 / -14 | – | – | +155 / -17 | – | +148 / -8 | +42 / -11 |
| financial_crisis_2007_09 | -49 / -57 | -43 / -51 | -64 / -68 | -42 / -46 | – | -45 / -54 | -7 / -15 |
| recovery_2009_10 | +95 / -12 | +63 / -13 | +65 / -11 | +45 / -12 | – | +5 / -12 | +16 / -11 |
| euro_crisis_2011_12 | -5 / -27 | +26 / -17 | +12 / -17 | -3 / -30 | – | +5 / -26 | -8 / -24 |
| bull_2012_15 | +90 / -13 | +82 / -7 | +68 / -24 | +66 / -17 | – | +68 / -10 | +19 / -14 |
| sideways_2015_16 | -1 / -22 | +4 / -18 | -2 / -23 | +1 / -17 | – | -6 / -22 | -14 / -22 |
| bull_2017 | +19 / -5 | +8 / -9 | +8 / -7 | +49 / -5 | – | +9 / -5 | +23 / -12 |
| selloff_2018 | -11 / -18 | -0 / -19 | -5 / -15 | -8 / -18 | – | -9 / -15 | -11 / -13 |
| covid_2020 | +6 / -40 | +5 / -33 | +4 / -34 | +24 / -31 | – | -26 / -45 | -23 / -33 |
| bull_2021 | +22 / -7 | +40 / -5 | +33 / -5 | +12 / -8 | – | +10 / -8 | +5 / -11 |
| rate_shock_2022 | -6 / -22 | -13 / -17 | -14 / -17 | -17 / -25 | – | +4 / -18 | -13 / -14 |
| bull_2023_24 | +50 / -10 | +62 / -9 | +51 / -8 | +52 / -8 | – | +18 / -8 | +4 / -23 |
| year_2025 | +29 / -14 | +4 / -23 | +8 / -22 | +60 / -17 | – | +37 / -19 | +7 / -11 |
| two_decades_2005_25 | +1268 / -57 | +877 / -51 | +316 / -68 | +536 / -32 | – | +257 / -53 | +19 / -45 |
| tune_2005_15 | +280 / -57 | +163 / -51 | +42 / -68 | +181 / -32 | – | +133 / -53 | +38 / -23 |
| check_2016_25 | +260 / -40 | +271 / -33 | +192 / -34 | +183 / -32 | – | +84 / -40 | -30 / -54 |
| two_decades_2005_25, budget grows | +1268 / -57 | +877 / -51 | +316 / -68 | +2698 / -39 | – | +553 / -60 | +27 / -51 |
| tune_2005_15, budget grows | +280 / -57 | +163 / -51 | +42 / -68 | +281 / -36 | – | +182 / -60 | +50 / -25 |
| check_2016_25, budget grows | +260 / -40 | +271 / -33 | +192 / -34 | +381 / -35 | – | +85 / -46 | -49 / -59 |

## Did the strategies beat the S&P 500 and the MSCI World?

**As shipped, with a fixed budget: no.** Over 2005–2025 the S&P 500 made +877 % in EUR and
momentum +536 %, dividend +257 %, news-event +19 %. Momentum is ahead of the MSCI World
(+316 %, understated before 2008) with half its drawdown.

The largest single reason is not stock picking. The budget is a fixed euro amount and orders are
capped at 250 EUR, so profits are never reinvested: after a few good years most of the account
is cash. Buy-and-hold compounds, the strategies do not. That is a deliberate safety choice, and
it makes a 20-year comparison lopsided.

**With a budget that grows with the account**, momentum reaches +2,698 % over 2005–2025
(drawdown -39 %) against +877 % for the S&P 500 and +1,268 % for the equal-weight index, and is
ahead of the S&P 500 in both halves (+281 % against +163 % in 2005–2015, +381 % against +271 %
in 2016–2025). Dividend (+553 %) and news-event (+27 %) stay behind either way.

How much of that to believe:

- The rules were chosen on 2005–2015 and only checked on 2016–2025. The family they come from
  (rank exit at 60–80 %, market filter on) beat the S&P 500 in both halves in all 12 members
  tried, with returns between +238 % and +408 % in the first half and +380 % and +1,265 % in the
  second. That spread is the noise: eight positions, and a handful of stocks carry the result.
- Without the nine biggest winners of the universe (argenx, Rheinmetall, ASML, Ferrari, Hermès,
  Fresenius, Inditex, AB InBev, Volkswagen) it is +1,410 % over 2005–2025 against +977 % for
  the index and +877 % for the S&P 500, measured with an empty screen (the shipped screen asks
  for a 1-year return of at least 10 %, which moved 2005–2015 from +381 % to +281 % on the full
  universe: another view of the noise).
- The survivorship bias described above is not removed by any of this. A momentum strategy in
  2019 would have held Wirecard.
- In short phases there is no pattern of beating the S&P 500: ahead in 2017, 2020 and 2025,
  behind in most of the others.

So: the rotation rule plus reinvested profits beat both benchmarks in this replay, on a biased
universe, with a wide error band. It is a reason to run it on paper, not evidence that it will
beat an ETF with real money.

## The momentum playbook, three versions

Mean over the phases without the long windows:

| playbook | data | return % | edge % | max drawdown % | buys | fees EUR | win % |
|---|---|---:|---:|---:|---:|---:|---:|
| v1 | synthetic | 11.5 | -2.4 | -21.5 | 87.1 | 164.1 | 28.8 |
| v2 | synthetic | 8.0 | -5.0 | -18.6 | 39.6 | 71.5 | 32.5 |
| v3 | synthetic | 9.9 | -3.7 | -23.3 | 31.6 | 54.5 | 41.4 |
| v1 | real | 11.4 | -18.3 | -20.1 | 80.6 | 148.3 | 30.0 |
| v2 | real | 19.5 | -10.3 | -17.8 | 32.0 | 53.9 | 35.8 |
| v3 | real | 25.6 | -4.7 | -20.7 | 26.3 | 39.8 | 46.0 |

- **v1** ran daily and sold on any close below the 200-day average. It bought 50–150 times per
  phase, won 30 % of its trades and paid 75–275 EUR in fees on a 2,000 EUR budget.
- **v2** ran weekly with one buy per run, a 3 % band around the 200-day average, a 15 % stop, a
  four-week rebuy pause and no buys while the broad market is below its 200-day average. Fewer
  trades, smaller drawdown, no better return on unseen data.
- **v3** (shipped) ranks the universe by 1-year return, buys from the best fifth while the
  market is above its 200-day average and sells a position only when it has fallen out of the
  better 60 %. No stop and no exit at the 200-day average: both sold leaders in dips that
  recovered. Fewest trades, highest win rate, best return on real data (in the synthetic worlds between
  v1 and v2). The price is the
  drawdown: nothing sells in a crash except the ranking, so it loses about as much as the
  market in 2007–09 (-42 % against -12 % for v2). Putting the 200-day exit back keeps the
  drawdown near -25 % and gives up about a third of the return.

Also tried without a consistent benefit: ranking by 6-month or 12-1 month return, a 20 % trailing stop,
monthly instead of weekly runs, parking idle cash in an MSCI World ETF (it adds the ETF's
drawdown to a strategy whose point is to be out of the market). Approving sells 0, 1, 3 or 5
days late barely moves the means.

## The other playbooks

**news-event** (changed in v2, with a cost). No new buys while the market is below its 200-day
average, lost more than 6 % in a month or is unusually volatile. It removes the disasters of
the first playbook on real data and gives up return everywhere else; in the synthetic worlds,
where good news works in any market, it costs most of the edge. It is a risk decision, not a
proven improvement. Independent of that: at 250 EUR per order and a holding period of at most
20 days, two fees are 0.8 % of every round trip.

**dividend** (unchanged). Market filter, volatility cap, trend filter and a narrower yield band
were tried; none improved the edge on both data sets.

**quality-value** (unchanged). Only replayable in synthetic worlds; nothing to tune against.

## Conclusions by market phase

- **Long bull markets** (2003–07, 2012–15, 2023–24): every strategy makes money and, with a
  fixed budget, nearly every one lags the index, because it is never fully invested.
- **Long bear markets** (2000–03, 2007–09): the market filter stops new buys, but v3 holds what
  it has. Momentum falls with the market; so does dividend, where the cut that triggers the
  sale comes after the fall.
- **Fast crash and rebound** (2020): v3's best phase against v2 (+24 % against -10 %), because
  it does not sell at the low. Dividend (-26 %) and news-event (-23 %) do.
- **Sideways and rotation** (2015–16, synthetic rotation): momentum earns nothing; quality and
  dividend are indifferent to it.
- **Rate shock** (2022): momentum's worst phase against the index (-17 % against -6 %): last
  year's winners were what got sold. Dividend names held up (+4 %).
- **Narrow trends** (2017, 2025): momentum is far ahead of every benchmark.

## Conclusions by strategy

- **momentum-trend**: the only strategy with a case against the benchmarks, and only with
  reinvested profits. Expect drawdowns of 30–40 %.
- **quality-value**: best risk-adjusted result in the synthetic worlds, by construction.
  Untested on real data. The agent run on German names had no fundamentals either (SEC filings
  cover US issuers), so this strategy stands on the least evidence.
- **dividend**: low turnover, behaves like the market with a value tilt, and lags all three
  benchmarks over 20 years. Good in 2011–12 and 2022, bad when dividends are cut across the
  board (2008, 2020).
- **news-event**: not shown to work. The synthetic result assumes the effect; the real proxy
  loses money. Keep it on paper until a real news history (the journal of live paper runs) says
  otherwise.

What the lab cannot tell: whether the model picks better than the rules. The journal records
the price at every rating, so paper trading over months is the test for that.
