# Strategy lab: replays across market phases

`sc-lab` replays the strategies day by day over market phases and compares them with an
equal-weight index of the same universe and with holding the S&P 500 or the MSCI World. It talks
to no broker and places no order.

```bash
sc-lab fetch                      # once: daily histories + dividends, S&P 500 and MSCI World in EUR (Yahoo Finance)
sc-lab run                        # all phases, shipped playbooks ("v3")
sc-lab run --variants v1 v2 v3 v3c --seeds 4 5 6 --out rows.json
sc-lab run --strategies momentum-trend --variants-file my.json --variants a b   # try parameters
sc-lab tournament                 # 48 price-based algorithms against each other, with robustness checks
sc-lab tournament --slot dividend # the same for variations of the dividend rules
sc-lab fetch --universe sp500 --sample 150 --name us && sc-lab tournament --data us   # another universe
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

## Tournament: 48 price-based algorithms against each other

`sc-lab tournament` runs the candidates of `sc_lab/candidates.py` in the momentum slot, with a
budget that grows with the account. They are ranked by the tuning window 2005–2015 alone. The
columns to its right were not used to rank: the check window 2016–2025, twelve replays of
2005–2025 on a random 70 % of the universe each, and the synthetic worlds (seeds 4–6).
% p.a. / maximum drawdown. Histories refetched on 2026-11-23; the tables above are from the
fetch of 2026-11-10, and the refetch alone moved the shipped playbook over 2005–2025 from
+2,698 % to +2,435 %.

| algorithm | 2005–15 % p.a. / drawdown | 2016–25 % p.a. / drawdown | samples: median % p.a. | worst % p.a. | beat S&P 500 | beat index | median drawdown | median Sharpe | synthetic return % | synthetic edge % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| flee_top10 | 18.4 / -22 | 19.8 / -17 | 16.4 | 12.4 | 12/12 | 10/12 | -21 | 1.02 | 4.2 | -6.7 |
| flee_exit80 | 18.1 / -20 | 21.7 / -18 | 18.0 | 15.0 | 12/12 | 12/12 | -20 | 1.12 | 4.8 | -8.5 |
| flee_trail25 | 17.6 / -21 | 19.3 / -17 | 16.5 | 13.3 | 12/12 | 12/12 | -21 | 1.04 | 6.6 | -6.5 |
| leaders_blend_flee | 17.3 / -21 | 19.6 / -17 | 16.8 | 13.3 | 12/12 | 12/12 | -21 | 1.05 | 6.3 | -6.8 |
| flee_world | 16.8 / -18 | 8.2 / -28 | 13.9 | 12.8 | 12/12 | 10/12 | -26 | 0.96 | 5.0 | -8.0 |
| leaders_flee | 16.1 / -18 | 17.9 / -17 | 16.5 | 13.6 | 12/12 | 12/12 | -21 | 1.05 | 5.0 | -8.0 |
| leaders_trail25 | 16.1 / -22 | 13.9 / -29 | 16.1 | 12.8 | 12/12 | 11/12 | -33 | 0.94 | 8.6 | -5.4 |
| flee_12_1 | 15.8 / -21 | 17.4 / -19 | 15.8 | 12.0 | 12/12 | 11/12 | -21 | 1.04 | 3.8 | -9.4 |
| flee_world_band2 | 15.4 / -19 | 13.1 / -31 | 12.4 | 10.4 | 10/12 | 5/12 | -36 | 0.82 | 6.7 | -7.2 |
| flee_sp500 | 15.2 / -16 | 11.3 / -25 | 11.7 | 9.5 | 7/12 | 1/12 | -34 | 0.80 | 5.0 | -8.0 |
| leaders_stop15 | 15.0 / -37 | 21.5 / -33 | 15.9 | 13.9 | 12/12 | 12/12 | -39 | 0.90 | 10.9 | -3.7 |
| flee_per_risk | 15.0 / -21 | 12.9 / -18 | 14.0 | 10.9 | 11/12 | 8/12 | -21 | 0.97 | 6.6 | -6.5 |
| leaders_top10 | 14.9 / -38 | 27.0 / -33 | 15.7 | 14.1 | 12/12 | 12/12 | -40 | 0.90 | 8.9 | -3.4 |
| flee_band3 | 14.9 / -29 | 18.6 / -22 | 14.7 | 12.4 | 12/12 | 9/12 | -31 | 0.89 | 8.8 | -5.4 |
| leaders_blend | 14.8 / -37 | 23.0 / -39 | 17.1 | 15.8 | 12/12 | 12/12 | -38 | 0.92 | 10.9 | -3.4 |
| breakout | 14.4 / -22 | 11.4 / -27 | 12.2 | 11.3 | 12/12 | 3/12 | -31 | 0.82 | 13.0 | -1.2 |
| leaders_top30 | 14.4 / -36 | 21.1 / -34 | 16.0 | 13.8 | 12/12 | 12/12 | -42 | 0.88 | 9.9 | -4.7 |
| leaders_calm | 14.2 / -38 | 18.9 / -34 | 17.0 | 13.9 | 12/12 | 12/12 | -42 | 0.93 | 12.0 | -2.2 |
| leaders_world | 14.2 / -37 | 16.9 / -36 | 16.4 | 14.1 | 12/12 | 12/12 | -38 | 0.90 | 9.9 | -4.4 |
| flee_breadth_band10 | 13.9 / -19 | 18.6 / -18 | 14.7 | 12.1 | 12/12 | 9/12 | -23 | 0.98 | 7.6 | -4.5 |
| leaders_12m | 13.9 / -38 | 17.6 / -34 | 16.8 | 15.3 | 12/12 | 12/12 | -43 | 0.90 | 9.9 | -4.4 |
| leaders_breadth | 13.9 / -40 | 24.2 / -33 | 17.1 | 14.8 | 12/12 | 12/12 | -40 | 0.91 | 12.0 | -1.5 |
| leaders_200d_wide | 13.8 / -27 | 15.4 / -29 | 15.4 | 12.6 | 12/12 | 10/12 | -29 | 0.93 | 9.3 | -4.9 |
| flee_band6 | 13.7 / -27 | 21.8 / -22 | 15.7 | 11.8 | 12/12 | 10/12 | -32 | 0.91 | 9.8 | -4.7 |
| leaders_exit80 | 13.7 / -47 | 29.0 / -35 | 16.8 | 12.4 | 12/12 | 11/12 | -49 | 0.90 | 10.2 | -4.4 |
| leaders_per_risk | 13.6 / -45 | 16.9 / -34 | 14.3 | 12.3 | 12/12 | 10/12 | -43 | 0.83 | 13.8 | -0.6 |
| leaders_12_1 | 13.5 / -40 | 22.1 / -35 | 14.4 | 13.1 | 12/12 | 12/12 | -43 | 0.83 | 11.6 | -3.0 |
| control_random_rotate | 13.5 / -18 | 0.1 / -44 | 10.2 | 7.0 | 1/12 | 0/12 | -38 | 0.74 | 2.8 | -9.7 |
| flee_breadth | 13.1 / -14 | 14.4 / -18 | 12.1 | 10.1 | 11/12 | 5/12 | -22 | 0.89 | 3.7 | -6.8 |
| flee_monthly | 13.1 / -27 | 23.1 / -26 | 11.8 | 8.4 | 8/12 | 1/12 | -33 | 0.77 | 6.2 | -5.1 |
| leaders_exit40 | 13.0 / -37 | 20.8 / -25 | 14.9 | 11.5 | 12/12 | 10/12 | -37 | 0.85 | 9.6 | -4.2 |
| leaders_monthly | 12.3 / -35 | 26.2 / -35 | 17.6 | 13.8 | 12/12 | 12/12 | -36 | 0.92 | 9.6 | -3.5 |
| flee_6m | 12.3 / -20 | 10.8 / -19 | 12.2 | 10.5 | 9/12 | 3/12 | -22 | 0.82 | 5.4 | -7.9 |
| leaders_6m | 12.1 / -28 | 13.7 / -36 | 15.4 | 12.5 | 12/12 | 11/12 | -36 | 0.88 | 10.4 | -4.0 |
| leaders_no_filter | 12.0 / -56 | 20.1 / -37 | 15.6 | 13.5 | 12/12 | 12/12 | -55 | 0.82 | 14.5 | 0.4 |
| flee_distance_band2 | 11.9 / -21 | 16.7 / -19 | 14.7 | 11.9 | 12/12 | 10/12 | -22 | 0.97 | 6.3 | -5.7 |
| control_random_hold | 11.7 / -66 | 18.1 / -37 | 11.8 | 10.3 | 10/12 | 2/12 | -66 | 0.65 | 9.4 | -5.1 |
| calm_risers | 11.6 / -41 | 5.7 / -34 | 10.1 | 8.6 | 4/12 | 0/12 | -42 | 0.69 | 9.3 | -1.2 |
| flee_distance | 11.6 / -19 | 10.3 / -24 | 12.5 | 9.8 | 9/12 | 5/12 | -21 | 0.91 | 3.6 | -7.2 |
| flee_calm | 11.6 / -23 | 15.5 / -17 | 13.0 | 9.8 | 9/12 | 7/12 | -23 | 0.88 | 9.9 | -2.9 |
| trend_v2 | 11.1 / -24 | 13.1 / -25 | 11.4 | 8.0 | 6/12 | 0/12 | -28 | 0.79 | 8.1 | -5.3 |
| leaders_200d | 10.8 / -25 | 14.7 / -25 | 13.4 | 12.3 | 12/12 | 8/12 | -27 | 0.85 | 6.6 | -6.7 |
| flee_random | 10.7 / -21 | -2.3 / -45 | 9.0 | 5.2 | 0/12 | 0/12 | -31 | 0.73 | -0.8 | -12.3 |
| near_high | 9.3 / -40 | 14.4 / -30 | 11.6 | 10.3 | 7/12 | 3/12 | -37 | 0.74 | 10.0 | -4.3 |
| leaders_3m | 8.7 / -34 | 13.4 / -35 | 11.2 | 9.6 | 6/12 | 0/12 | -37 | 0.69 | 4.9 | -9.1 |
| dip_target | 6.4 / -21 | 2.5 / -28 | 6.2 | 5.3 | 0/12 | 0/12 | -22 | 0.57 | -2.2 | -11.2 |
| pullback | 5.9 / -24 | 7.6 / -20 | 6.5 | 5.2 | 0/12 | 0/12 | -23 | 0.60 | 0.5 | -8.9 |
| dip_20d | 1.2 / -29 | -0.4 / -39 | 4.1 | 2.7 | 0/12 | 0/12 | -26 | 0.41 | -4.7 | -13.1 |
| *hold the index* | 12.6 / -57 | 13.4 / -40 | – | – | – | – | – | – | – | – |
| *hold the S&P 500* | 9.0 / -51 | 13.8 / -33 | – | – | – | – | – | – | – | – |
| *hold the MSCI World* | 3.2 / -68 | 11.1 / -34 | – | – | – | – | – | – | – | – |

What it shows:

- **The universe does a lot of the work.** `control_random_hold` buys eight stocks at random and
  keeps them: 11.8 % a year in the median sample, ahead of the S&P 500 in 10 of 12. "Beats the
  S&P 500" is therefore not a test of an algorithm here. Beating the index of the same universe
  and beating the random control are.
- **Picking leaders is the part that holds up.** Every rotation by strength over 6 to 12 months, with any
  of the entry filters, exit ranks from 40 to 80 and weekly or monthly runs, lands between 14.3
  and 17.6 % a year in the median sample and beats the index in at least 10 of 12 samples: about
  5 points a year over the random control. Rotating at random with the same rules
  (`control_random_rotate`) loses to the index in all 12.
- **Short lookbacks and dip buying do not work on this data.** 3-month leaders, stocks near
  their high, low-volatility risers and all three buy-the-dip rules end below the random control.
- **Leaving with the market halves the drawdown; whether it costs return depends on the
  signal.** Selling everything when the universe's own index closes below its 200-day average
  (`leaders_flee` and relatives) keeps the return and cuts the median drawdown from -43 % to
  -21 %, also when sells are approved five days late. The same rule on a neighbouring signal
  gives up 2 to 5 points a year: market breadth 12.1 %, average distance from the 200-day
  average 12.5 %, the MSCI World 13.9 %, the S&P 500 11.7 %. One good result among six ways to
  measure the same thing is not a finding, and the agent cannot compute the one that worked. In
  the synthetic worlds the exit costs return in every version. Timing with random picks
  (`flee_random`) is worth nothing. So `momentum-trend` keeps the market filter for buys
  only; see the US cross-check and `momentum-defensive` below.
- **Stops and trend exits per stock** give up return for a smaller drawdown, as before; the 15 %
  stop changes little.
- Nothing here is better than the shipped rule (`leaders_12m` with a small screen) by a margin
  larger than the spread between neighbours. It stays.

## Cross-check on US stocks

The same tournament on 147 stocks drawn at random from today's S&P 500, in EUR
(`sc-lab fetch --universe sp500 --sample 150 --name us`, then `--data us`). No synthetic worlds.

| algorithm | 2005–15 % p.a. / drawdown | 2016–25 % p.a. / drawdown | samples: median % p.a. | worst % p.a. | beat S&P 500 | beat index | median drawdown | median Sharpe | synthetic return % | synthetic edge % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| leaders_blend_flee | 22.3 / -33 | 20.6 / -36 | 18.5 | 13.5 | 12/12 | 8/12 | -38 | 0.84 | – | – |
| trend_v2 | 22.1 / -34 | 18.2 / -27 | 17.2 | 10.0 | 11/12 | 6/12 | -32 | 0.81 | – | – |
| flee_world | 20.3 / -21 | 16.1 / -35 | 18.6 | 13.2 | 12/12 | 7/12 | -33 | 0.93 | – | – |
| leaders_flee | 19.4 / -29 | 16.2 / -36 | 17.6 | 12.8 | 12/12 | 7/12 | -35 | 0.82 | – | – |
| flee_sp500 | 18.9 / -19 | 25.5 / -39 | 18.2 | 12.6 | 12/12 | 7/12 | -32 | 0.91 | – | – |
| leaders_trail25 | 17.3 / -40 | 21.6 / -36 | 16.8 | 11.4 | 11/12 | 4/12 | -42 | 0.76 | – | – |
| leaders_top10 | 16.9 / -48 | 23.7 / -37 | 15.5 | 12.1 | 12/12 | 1/12 | -56 | 0.69 | – | – |
| leaders_3m | 16.1 / -43 | 20.2 / -33 | 14.0 | 10.3 | 10/12 | 2/12 | -45 | 0.69 | – | – |
| leaders_200d | 15.9 / -48 | 15.9 / -37 | 17.9 | 10.7 | 11/12 | 9/12 | -38 | 0.79 | – | – |
| pullback | 15.7 / -22 | 11.7 / -28 | 11.4 | 8.6 | 4/12 | 0/12 | -24 | 0.71 | – | – |
| leaders_12_1 | 15.7 / -49 | 23.9 / -38 | 15.2 | 11.7 | 12/12 | 1/12 | -56 | 0.68 | – | – |
| breakout | 14.4 / -38 | 21.2 / -34 | 14.1 | 10.8 | 11/12 | 0/12 | -33 | 0.76 | – | – |
| flee_breadth | 14.3 / -32 | 12.2 / -35 | 12.3 | 8.8 | 8/12 | 0/12 | -33 | 0.68 | – | – |
| leaders_6m | 14.0 / -65 | 24.6 / -36 | 17.6 | 13.9 | 12/12 | 7/12 | -57 | 0.76 | – | – |
| leaders_12m | 13.9 / -61 | 26.9 / -40 | 14.8 | 11.2 | 11/12 | 1/12 | -59 | 0.67 | – | – |
| leaders_no_filter | 13.7 / -62 | 23.4 / -37 | 14.1 | 11.9 | 12/12 | 1/12 | -62 | 0.64 | – | – |
| leaders_blend | 13.5 / -63 | 22.8 / -38 | 17.3 | 11.0 | 11/12 | 6/12 | -57 | 0.72 | – | – |
| control_random_hold | 12.4 / -66 | 21.5 / -40 | 27.1 | 12.9 | 12/12 | 9/12 | -60 | 0.88 | – | – |
| leaders_monthly | 12.3 / -56 | 29.6 / -38 | 15.8 | 14.3 | 12/12 | 1/12 | -53 | 0.71 | – | – |
| calm_risers | 11.6 / -32 | 10.4 / -31 | 11.1 | 10.4 | 1/12 | 0/12 | -38 | 0.67 | – | – |
| near_high | 9.8 / -50 | 17.7 / -34 | 10.8 | 8.2 | 3/12 | 0/12 | -42 | 0.61 | – | – |
| leaders_exit80 | 7.9 / -66 | 21.3 / -35 | 14.4 | 9.7 | 10/12 | 0/12 | -62 | 0.65 | – | – |
| dip_20d | 4.2 / -36 | 8.5 / -26 | 7.4 | 4.6 | 0/12 | 0/12 | -35 | 0.52 | – | – |
| flee_random | 3.8 / -49 | 4.0 / -26 | 9.4 | 7.0 | 1/12 | 0/12 | -39 | 0.66 | – | – |
| control_random_rotate | 3.7 / -48 | 2.7 / -38 | 8.2 | 4.2 | 0/12 | 0/12 | -40 | 0.54 | – | – |
| *hold the index* | 16.9 / -50 | 17.4 / -38 | – | – | – | – | – | – | – | – |
| *hold the S&P 500* | 9.2 / -51 | 14.0 / -33 | – | – | – | – | – | – | – | – |
| *hold the MSCI World* | 3.3 / -68 | 11.3 / -34 | – | – | – | – | – | – | – | – |

- **The bias is larger here.** Today's S&P 500 members at equal weight made 16.9 % a year in
  2005–2015 against 9.2 % for the real S&P 500: seven points a year from knowing who is still
  in the index. Eight random stocks held for 20 years have a median of 27 % a year (one of
  them is usually a Nvidia).
- **The European result for plain leader rotation does not repeat.** `leaders_12m`, the shipped
  rule, beats the index of its own universe in 1 of 12 samples (12 of 12 in Europe) and has a
  median drawdown of -59 %.
- **Leaving with the market does repeat, as protection.** Every version that sells when a market
  index is below its 200-day average has a median drawdown of -32 to -38 % instead of -59 %,
  and here it also earns more (17.6 to 18.6 % against 14.8 %). Which index is used matters
  less than in Europe.
- Dip buying, stocks near their high and low-volatility risers fail here too.

## A second momentum template: momentum-defensive

`momentum-defensive` is the shipped rotation plus one rule: when an MSCI World ETF closes below
its 200-day average, buy nothing and sell everything. The agent can read that signal with
`scan_securities`. It is a separate template because the evidence does not decide between the
two; the owner's tolerance for drawdowns does.

| | momentum-trend | momentum-defensive |
|---|---:|---:|
| Europe, 12 samples of 2005–2025: median % p.a. / drawdown / Sharpe | 15.4 / -40 / 0.84 | 13.4 / -25 / 0.94 |
| US, the same | 14.5 / -59 / 0.66 | 18.4 / -33 / 0.92 |
| Europe 2005–2015 (rules chosen here) | +308 % / -38 | +441 % / -18 |
| Europe 2016–2025 (check) | +423 % / -34 | +128 % / -28 |
| US 2005–2015 | +241 % / -61 | +661 % / -21 |
| US 2016–2025 | +758 % / -35 | +342 % / -35 |
| 2007–09, Europe / US | -42 % / -44 % | -4 % / +2 % |
| 2020, Europe / US | +24 % / +13 % | +3 % / -6 % |
| synthetic worlds: mean return / drawdown | +9.9 % / -23 | +5.0 % / -21 |

Budget growing with the account, except the last row. The defensive rule earned its keep once,
in 2008. Since 2016 every sell-off turned within months, the rule sold near the low and bought
back higher, and it lost to plain rotation in both regions, as it does in the synthetic worlds.
It is insurance against a long bear market, paid for in every short one. Approving its sells
five days late changes little (median drawdown -33 % instead of -25 % in Europe).

## Dividend tournament

`sc-lab tournament --slot dividend`: fourteen variations of the dividend rules (yield bands,
dividend growth, trend and market filters, combined with strength or weakness of the price).

| algorithm | 2005–15 % p.a. / drawdown | 2016–25 % p.a. / drawdown | samples: median % p.a. | worst % p.a. | beat S&P 500 | beat index | median drawdown | median Sharpe | synthetic return % | synthetic edge % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| dividend_two_buys | 11.4 / -57 | 7.3 / -43 | 9.5 | 7.9 | 2/12 | 0/12 | -56 | 0.58 | 16.0 | 5.2 |
| dividend_growers | 11.3 / -59 | 10.4 / -42 | 10.5 | 8.7 | 2/12 | 0/12 | -50 | 0.65 | 21.3 | 7.6 |
| dividend_uptrend | 11.1 / -54 | 8.2 / -41 | 9.3 | 8.0 | 0/12 | 0/12 | -45 | 0.60 | 12.4 | 3.6 |
| dividend_market_filter | 10.9 / -53 | 3.4 / -44 | 9.2 | 8.3 | 0/12 | 0/12 | -44 | 0.60 | 13.2 | 3.5 |
| dividend_fast_growers | 10.7 / -55 | 10.6 / -41 | 9.9 | 9.3 | 2/12 | 0/12 | -49 | 0.63 | 20.1 | 5.7 |
| dividend_shipped | 10.2 / -59 | 5.8 / -47 | 9.4 | 8.2 | 0/12 | 0/12 | -55 | 0.58 | 16.6 | 5.9 |
| dividend_calm | 9.5 / -63 | 5.7 / -43 | 7.5 | 6.6 | 0/12 | 0/12 | -53 | 0.52 | 7.1 | 2.8 |
| dividend_high_yield | 9.4 / -60 | 6.0 / -44 | 8.1 | 6.9 | 0/12 | 0/12 | -57 | 0.54 | 7.4 | 3.4 |
| dividend_growers_leaders | 9.3 / -54 | 14.8 / -38 | 10.7 | 8.2 | 0/12 | 0/12 | -50 | 0.66 | 14.3 | 3.5 |
| dividend_laggards | 9.1 / -49 | 9.0 / -43 | 8.9 | 7.0 | 0/12 | 0/12 | -47 | 0.60 | 11.8 | 3.8 |
| dividend_low_yield | 9.0 / -50 | 8.9 / -36 | 8.9 | 8.0 | 0/12 | 0/12 | -49 | 0.56 | 18.3 | 4.7 |
| dividend_flee | 8.9 / -16 | 5.1 / -23 | 7.2 | 6.0 | 0/12 | 0/12 | -22 | 0.67 | 5.8 | -1.5 |
| dividend_leaders | 7.7 / -48 | 7.5 / -40 | 9.4 | 7.4 | 0/12 | 0/12 | -53 | 0.59 | 10.9 | 4.1 |
| dividend_leaders_rotate | 7.2 / -50 | 7.9 / -43 | 8.9 | 6.9 | 0/12 | 0/12 | -49 | 0.59 | 8.4 | 2.4 |
| *hold the index* | 12.6 / -57 | 13.4 / -40 | – | – | – | – | – | – | – | – |
| *hold the S&P 500* | 9.0 / -51 | 13.8 / -33 | – | – | – | – | – | – | – | – |
| *hold the MSCI World* | 3.2 / -68 | 11.1 / -34 | – | – | – | – | – | – | – | – |

None beats the index of its universe in any of the 12 samples, and none reaches the
random control of the momentum table (11.8 % a year). Requiring growing dividends is the best
of them, a market exit halves the drawdown at the usual cost. On real data this strategy is
replayed from payment history alone, without the cash-flow cover the playbook asks for, so this
is a verdict on the price-and-payment screen, not on the agent reading a balance sheet. The
template stays unchanged.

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
