# Strategy lab: replays across market phases

`sc-lab` replays the four strategies day by day over market phases and compares them with an
equal-weight index of the same universe. It talks to no broker and places no order.

```bash
sc-lab fetch                      # once: full daily histories + dividends (Yahoo Finance, EUR listings)
sc-lab run                        # all phases, shipped playbooks ("v2")
sc-lab run --variants v1 v2 --seeds 4 5 6 --out rows.json
sc-lab run --strategies momentum-trend --variants-file my.json --variants a b   # try parameters
```

## What is replayed, and what is not

- **Rules, not the model.** A language model cannot be replayed over thousands of days, and on
  real history it would know how things turned out. `sc_lab/policy.py` applies each playbook's
  screen and kill criteria mechanically. The results say whether the *rules* are sound. They say
  nothing about the agent's judgement on top of them.
- **Executor limits as shipped:** 250 EUR per order, 500 EUR a day, 1,500 EUR a week, two orders a
  day, whole shares, 0.99 EUR per order. Decisions use data up to the previous close and fill at
  the next close. Sells wait one more day (the owner approves them by hand).
- **Synthetic worlds** (9 scenarios, 48 fictional companies, 8 sectors): prices, quarterly
  results, profit warnings, dividend cuts, rumours that fade, macro events. Fundamentals are
  published point in time. Trend persistence is calibrated to real data (rank correlation of
  12-1 month return with the next quarter: 0.045 synthetic, 0.049 real). These worlds encode
  assumptions: that quality and cheapness pay, and that confirmed earnings surprises drift. A
  strategy doing well there shows it harvests the assumed effect, not that the effect exists.
- **Real histories** (71 DAX 40 / EURO STOXX 50 names, 14 phases from 2000 to 2025). Limits:
  - Today's index members only: **survivorship bias** flatters every result and the index.
  - No historical fundamentals and no news archive. `quality-value` cannot be replayed.
    `dividend` uses payment history instead of cash-flow cover. `news-event` uses a one-day jump
    of 5 % against the market as a stand-in for "material news", which is a poor stand-in.
  - Prices from an unofficial source; unadjusted splits and unit errors are repaired heuristically.
- **Edge** = return − average exposure × index return: what picking and timing added over holding
  the index with the same share of the budget invested.

## Results, shipped playbooks

Return % / maximum drawdown %. Synthetic phases are the mean of seeds 4–6, which were not used
for tuning. The real phases *were* used for tuning (see below).

| phase | index | momentum-trend | quality-value | dividend | news-event |
|---|---:|---:|---:|---:|---:|
| bull | +62 / -9 | +43 / -10 | +68 / -11 | +56 / -9 | +6 / -14 |
| bear | -39 / -49 | -12 / -15 | -16 / -30 | -12 / -24 | -3 / -6 |
| crash_v | +20 / -33 | +8 / -24 | +29 / -28 | +16 / -18 | +5 / -13 |
| sideways | +9 / -17 | -2 / -18 | +14 / -19 | +12 / -12 | +8 / -6 |
| bubble_burst | -1 / -46 | +18 / -22 | +11 / -37 | +10 / -32 | +21 / -7 |
| rate_shock | -5 / -27 | -10 / -23 | +1 / -25 | +3 / -13 | +6 / -11 |
| geo_shock | +16 / -22 | +18 / -17 | +20 / -23 | +19 / -21 | -10 / -18 |
| rotation | +15 / -9 | -9 / -21 | +31 / -11 | +25 / -10 | +11 / -9 |
| earnings_storm | +2 / -19 | +6 / -17 | +17 / -20 | +22 / -11 | +23 / -7 |
| dotcom_bust_2000_03 | -31 / -47 | -23 / -33 | – | -23 / -30 | -43 / -49 |
| bull_2003_07 | +207 / -15 | +123 / -17 | – | +148 / -8 | +38 / -11 |
| financial_crisis_2007_09 | -51 / -59 | -11 / -22 | – | -45 / -54 | -5 / -13 |
| recovery_2009_10 | +83 / -13 | +38 / -10 | – | +5 / -12 | +16 / -11 |
| euro_crisis_2011_12 | -11 / -28 | -6 / -22 | – | +5 / -26 | +0 / -14 |
| bull_2012_15 | +78 / -13 | +55 / -16 | – | +68 / -10 | +22 / -12 |
| sideways_2015_16 | -6 / -24 | -9 / -18 | – | -6 / -22 | -21 / -27 |
| bull_2017 | +16 / -5 | +39 / -5 | – | +9 / -5 | +23 / -12 |
| selloff_2018 | -14 / -19 | -9 / -13 | – | -9 / -15 | -5 / -8 |
| covid_2020 | +3 / -40 | -8 / -24 | – | -26 / -45 | -25 / -35 |
| bull_2021 | +19 / -7 | +10 / -7 | – | +10 / -8 | +5 / -11 |
| rate_shock_2022 | -9 / -24 | -23 / -25 | – | +4 / -18 | -13 / -15 |
| bull_2023_24 | +40 / -10 | +45 / -10 | – | +18 / -8 | -2 / -24 |
| year_2025 | +25 / -15 | +58 / -18 | – | +37 / -19 | +7 / -11 |
| two_decades_2005_25 | +630 / -59 | +286 / -20 | – | +257 / -53 | +22 / -43 |

First playbooks (v1) against the shipped ones (v2), mean over phases without the 20-year run:

| strategy | data | version | return % | edge % | max drawdown % | buys | fees EUR | win % |
|---|---|---|---:|---:|---:|---:|---:|---:|
| momentum-trend | synthetic | v1 | 11.5 | 2.3 | -21.5 | 87.1 | 164.1 | 28.8 |
| momentum-trend | synthetic | v2 | 6.7 | -2.4 | -18.5 | 37.7 | 67.9 | 31.9 |
| momentum-trend | real | v1 | 11.4 | -11.8 | -20.1 | 80.6 | 148.3 | 30.0 |
| momentum-trend | real | v2 | 19.9 | -3.9 | -17.1 | 30.7 | 51.6 | 36.8 |
| quality-value | synthetic | v1 = v2 | 19.6 | 11.5 | -22.7 | 17.7 | 27.0 | 52.6 |
| dividend | synthetic | v1 = v2 | 16.6 | 10.0 | -16.7 | 7.5 | 7.6 | 55.0 |
| dividend | real | v1 = v2 | 14.0 | -5.1 | -20.1 | 21.9 | 31.3 | 47.5 |
| news-event | synthetic | v1 | 19.0 | 15.0 | -12.6 | 45.7 | 88.9 | 55.0 |
| news-event | synthetic | v2 | 7.3 | 3.1 | -10.0 | 28.3 | 54.9 | 51.7 |
| news-event | real | v1 | -0.8 | -9.4 | -27.7 | 76.4 | 148.7 | 41.4 |
| news-event | real | v2 | -0.1 | -13.1 | -18.0 | 46.1 | 89.8 | 40.1 |

## What changed in the playbooks, and how sure that is

**momentum-trend** (changed). The first playbook ran daily and sold on any close below the
200-day average. On real data it bought 50–150 times per phase, won 30 % of its trades and paid
75–275 EUR in fees on a 2,000 EUR budget: it was whipsawed around the average. Now: weekly run,
one buy per run, entry at least 3 % above and exit 3 % below the 200-day average, no rebuy for
four weeks after a sale, no new buys while the broad market is below its 200-day average.
Trades and fees fall by about two thirds and the drawdown shrinks in both data sets. Return
improves on real data (where the parameters were chosen) and *falls* on unseen synthetic seeds.
So: less churn and less risk are established; a higher return is not.

**news-event** (changed, with a cost). New rule: no new buys while the market is below its
200-day average, lost more than 6 % in a month or is unusually volatile. It removes the
disasters of the first playbook on real data (drawdown -79 % in 2000–03 and -72 % in 2007–09
become -49 % and -13 %) and gives up return everywhere else; in the synthetic worlds, where
good news works in any market, it costs most of the edge. It is a risk decision, not a proven
improvement. Independent of that: at 250 EUR per order and a holding period of at most 20 days,
two fees are 0.8 % of every round trip, and the strategy needs frequent trades. That alone ate
9–15 % of the 1,000 EUR budget per phase.

**dividend** (unchanged). Market filter, volatility cap, trend filter and a narrower yield band
were tried; none improved the edge on both data sets.

**quality-value** (unchanged). Only replayable in synthetic worlds; nothing to tune against.

Also tried without benefit for momentum: ranking by 12-1 month return, a 20 % trailing stop.
Approving sells 0, 1, 3 or 5 days late barely moves the means: manual sells are not what costs
money here.

## Conclusions by market phase

- **Long bull markets** (2003–07, 2012–15, 2023–24): every strategy makes money and every one
  lags the index. They are never fully invested and they sell winners on kill criteria. None of
  these rule sets beats buying the index and holding it over 2005–2025 (+630 % against +286 %
  and +257 %), though momentum got there with a third of the drawdown.
- **Long bear markets** (2000–03, 2007–09): momentum's exits and market filter limit the loss
  (-11 % against -51 % in 2007–09). The dividend screen does not protect: payers fall with the
  market and the cut that triggers the sale comes after the fall (-45 %).
- **Fast crash and rebound** (2020): the worst case for everything that sells on weakness.
  Positions are sold near the low and bought back late. Momentum -8 %, dividend -26 %,
  news-event -25 % against an index at +3 %.
- **Sideways and rotation** (2015–16, synthetic rotation): momentum loses on breakouts that
  fail. Quality and dividend are indifferent to it.
- **Rate shock** (2022): momentum's worst phase relative to the index (-23 % against -9 %),
  because last year's winners were what got sold. Dividend names held up (+4 %).
- **Late, narrow trends** (2017, 2023–24, 2025): the only phases where momentum clearly beats
  the index.

## Conclusions by strategy

- **momentum-trend**: a drawdown limiter that pays for it in bull markets and whipsaws. Fits
  an owner who cares more about not sitting through a -50 % than about matching the index.
- **quality-value**: best risk-adjusted result in the synthetic worlds, by construction.
  Untested on real data. The agent run on German names had no fundamentals either (SEC filings
  cover US issuers), so this strategy currently stands on the least evidence.
- **dividend**: low turnover, low fees, behaves like the market with a value tilt. Good in
  2011–12 and 2022, bad when dividends are cut across the board (2008, 2020).
- **news-event**: not shown to work. The synthetic result assumes the effect; the real proxy
  loses money before and after the change. Fees weigh heaviest here. Keep it on paper until a
  real news history (the journal of live paper runs) says otherwise.

What the lab cannot tell: whether the model picks better than the rules. The journal records
the price at every rating, so paper trading over months is the test for that.
