# Strategy lab: replays across market phases

`sc-lab` replays the strategies day by day over market phases and compares them with an
equal-weight index of the same universe and with holding the S&P 500 or the MSCI World. It talks
to no broker and places no order.

```bash
sc-lab fetch                      # once: daily histories + dividends, S&P 500 and MSCI World in EUR (Yahoo Finance)
sc-lab run --pivot                # all phases, shipped playbooks ("v4"), strategies as columns
sc-lab run --variants v1 v2 v3 v4 v4c --seeds 4 5 6 --out rows.json
sc-lab run --strategies momentum-trend --variants-file my.json --variants a b   # try parameters
sc-lab tournament                 # price-based algorithms against each other, with robustness checks
sc-lab tournament --slot dividend # the same for variations of the dividend rules
sc-lab fetch --universe sp500 --sample 150 --name us && sc-lab tournament --data us   # another universe
sc-lab tournament --data real us  # both together
sc-lab fetch --universe sp500 --sample 150 --exclude us --name us2   # a second sample without overlap, to see what repeats
sc-lab fetch --universe sp500 --exclude us us2 --name us3              # the rest: untouched data to check a rule after it was chosen
sc-lab walkforward --data real us # each year, follow the algorithm with the best record: does choosing work?
sc-lab scoreboard --data real us us2 us3   # the table of "The short version"
```

## The short version

The better the data, the less was left. On the fairest data in this document (the whole
S&P 500, a stock buyable only from the day it joined the index, the companies that left added
as far as their prices still exist), against random baskets of eight stocks from the same
list, to the end of 2025:

| | from 2011 | from 2016 |
|---|---:|---:|
| median random basket, % a year / Sharpe | 15.2 / 0.82 | 14.8 / 0.73 |
| S&P 500, held | 15.0 | 14.0 |
| momentum-trend (budget and limits grow with the account) | 16.7 / 0.74 | 21.8 / 0.87 |
| ... baskets beaten of 50, by return / by Sharpe | 36 / 11 | 48 / 45 |
| momentum-defensive | 15.0 / 0.80 | 7.5 / 0.45 |
| dividend | 13.1 / 0.80 | 7.1 / 0.47 |
| momentum-trend on the fixed budget as shipped | 9.7 / 0.62 | 14.5 / 0.81 |
| momentum-hold on the fixed budget | 11.6 / 0.57 | 41.5 / 1.12 |

- **momentum-trend** earns somewhat more than a random basket and the index fund when its
  order limits grow with the account, with more risk from 2011. That lead is the years since
  2020, in which every form of the rotation beats nearly every basket; in 2011-2019 it was
  behind nearly all of them, in 2005-2010 ahead at some settings only. On the fixed budget as
  shipped it earns less than nearly every basket.
- **momentum-defensive** pays in a decade with a long fall (2008) and costs in one without.
  It has the smaller drawdowns; from 2016 it earned half of what the index did.
- **dividend** earns a little less than a random basket in four stretches of five and is
  calmer in three; **quality-value** can be
  replayed for 20 months only, in which it beat 36 of 50 baskets and lagged the index; **news-event** has no evidence behind it.
- **momentum-hold** (buy leaders, keep them) beats the rotation on a fixed budget from every
  start, and is otherwise one basket among baskets: first or last, never in between.
- On the DAX with join dates the rotation beats every random basket over the twenty years.
  By stretch it is ahead in 2005-2010 and 2023-2025 and in the middle or behind in between.
  The CAC 40 with join dates: in the middle over twenty years, ahead in 2005-2010 and
  2017-2019. The three markets agree only on 2005-2010.
- 209 of the 307 companies that left the S&P 500 since 2011 have no prices any more and are
  still missing. They are the takeovers and the bankruptcies.

Nothing here is a reason to expect any template to beat a broad index fund. Whether the agent,
which reads news and reports and does not follow these rules mechanically, picks better than
the rules is a question only paper trading over months can answer.

### As it looked on lists of today's index members

The tables from here on were measured before the join dates and the departed companies were
added, on lists of today's members. They are kept as measured; read them as an upper bound.

**Playbook v5.** Since playbook v5 the two momentum templates no longer leave out leaders
that move together. In every table below, "momentum-trend" and "momentum-defensive" on the
lines "without correlated names" are the playbooks as they were until v4, and the lines above
them ("strongest fifth, sold by rank", "out when the world market is weak") are the templates
as shipped now. Why: "The correlation rule, taken out again".

Four universes of today's index members (Europe, and three samples of the S&P 500 that share
no stock; the third was fetched last and used only to check), 2005–2025, budget growing with
the account. Median of 12 replays on a random 70 % of each universe: % a year / maximum
drawdown / Sharpe, and in how many of the 12 the rule beat the index of its universe.

| rule | Europe | US 1 | US 2 | US 3 (holdout) | more return than random picks in | more return per risk in |
|---|---:|---:|---:|---:|---:|---:|
| strongest fifth, sold by rank | 16.7 / -43 / 0.91 (12) | 14.6 / -59 / 0.65 (2) | 12.7 / -55 / 0.64 (0) | 18.8 / -47 / 0.82 (11) | 2 of 4 | 2 of 4 |
| ... without correlated names (momentum-trend) | 18.2 / -35 / 1.00 (12) | 15.3 / -50 / 0.72 (4) | 15.8 / -57 / 0.72 (3) | 18.3 / -43 / 0.85 (6) | 3 of 4 | 3 of 4 |
| strongest fifth, out when the world market is weak | 13.9 / -26 / 0.96 (10) | 18.6 / -33 / 0.93 (7) | 12.8 / -29 / 0.71 (0) | 22.5 / -39 / 1.04 (12) | 2 of 4 | 4 of 4 |
| ... without correlated names (momentum-defensive) | 11.9 / -19 / 1.02 (1) | 18.4 / -36 / 1.00 (7) | 13.7 / -29 / 0.81 (0) | 20.1 / -38 / 1.02 (11) | 3 of 4 | 4 of 4 |
| eight random stocks, held | 11.8 / -66 / 0.65 (2) | 27.1 / -60 / 0.88 (9) | 13.7 / -51 / 0.68 (0) | 13.2 / -53 / 0.69 (0) | – | – |
| random stocks, rotated by the same rules | 9.9 / -36 / 0.71 (0) | 8.0 / -40 / 0.52 (0) | 9.7 / -38 / 0.61 (0) | 12.2 / -34 / 0.76 (0) | 0 of 4 | 2 of 4 |
| buy the dip | 4.4 / -26 / 0.42 (0) | 7.2 / -35 / 0.50 (0) | 7.8 / -33 / 0.53 (0) | 12.1 / -37 / 0.73 (0) | 0 of 4 | 1 of 4 |

- Whether picking leaders earns more than picking at random depends on the universe: yes in
  two or three of four. The 27 % of the random picks in US 1 is a lottery ticket (a sample with
  Nvidia), which is the point of a control. Against 100 draws of the control instead of one
  (see "One random control is one lottery ticket"), the rule beats nearly all of them in
  Europe and the holdout, three quarters in US 1 and none in US 2.
- Leaving when the world market is below its 200-day average gives more return per risk than
  random picks in all four universes and cuts the drawdown by a third to a half. That is the
  best-supported statement in this document, and it rests on the first decade: against 100
  random draws the exit is ahead nearly everywhere in 2005-2015 (with 2008 in it) and behind
  most draws in three of four universes in 2016-2025 (see "One random control is one lottery
  ticket"). It is insurance against a long fall, paid for in the years without one.
- A fifth universe fetched after all of the above (138 eurozone stocks of the MSCI EMU that
  are in none of the others) repeats it: momentum-trend ahead of 99 of 100 random draws in
  both decades, the market exit ahead in the first and behind every draw in the second, the
  dividend playbook behind 87 draws by return and ahead of 79 by return per risk.
- All of this is with budget and order limits growing with the account. With the shipped
  fixed budget, or with `reinvest_profits` and the shipped order limits, momentum-trend earns
  no more than random stocks that are simply held; what remains is the smoother ride (see
  "With the account as shipped").
- **The largest caveat, found last.** Once a rule may buy a US stock only from the day it
  joined the S&P 500, the return edge of the momentum templates is gone in two of the three
  US universes (ahead of 0 and 3 of 100 random draws instead of 88 and 59) and they earn less
  than the S&P 500 there. Much of what the replays above credit to picking leaders was buying
  future index members before they were members. See "Only from the day it joined the index".
  For the DAX the dates exist too: there the plain rotation keeps its place (ahead of all 100
  draws) and momentum-trend with its correlation rule loses it (2 of 100). For the other
  European stocks there are no dates, so those results stand untested on this point.
- No rule beats the index of its own universe everywhere, and every number here is flattered
  by using today's index members.
- Dip buying and rotating without a reason to pick fail everywhere.

The rest of the document is how these numbers came about, what was tried and dropped, and what
the replay cannot show.

## What is replayed, and what is not

- **Rules, not the model.** A language model cannot be replayed over thousands of days, and on
  real history it would know how things turned out. `sc_lab/policy.py` applies each playbook's
  screen and kill criteria mechanically. The results say whether the *rules* are sound. They say
  nothing about the agent's judgement on top of them.
- **Executor limits as shipped:** 250 EUR per order, 500 EUR a day, 1,500 EUR a week, two orders a
  day, whole shares, 0.99 EUR per order, a fixed budget per strategy. Decisions use data up to
  the previous close and fill at the next close. Sells wait one more day (the owner approves
  them by hand).
- **Synthetic worlds** (14 scenarios, 48 fictional companies, 8 sectors): prices, quarterly
  results, profit warnings, dividend cuts, rumours that fade, macro events. Fundamentals are
  published point in time. Trend persistence is calibrated to real data (rank correlation of
  12-1 month return with the next quarter: 0.045 synthetic, 0.049 real). These worlds encode
  assumptions: that quality and cheapness pay, and that confirmed earnings surprises drift. A
  strategy doing well there shows it harvests the assumed effect, not that the effect exists.
- **Real histories** (72 DAX 40 / EURO STOXX 50 names, 14 phases from 2000 to 2025, plus
  2005–2025 as a whole and split into 2005–2015 and 2016–2025). Limits:
  - **Today's index members only.** Companies that went bankrupt or were dropped are missing
    (Wirecard is not in the data), and companies that were promoted because they rose
    (Rheinmetall, argenx) are in it from the start. This flatters the index and every strategy,
    and it flatters momentum most: the replay may buy a future index member before it was one.
  - Annual reports only for the last four fiscal years (`sc-lab fetch --fundamentals`), so
    `quality-value` and the cash-flow cover of `dividend` can be replayed from May 2024 only; see
    "On real annual reports". Before that `quality-value` holds nothing and `dividend` uses the
    payment history. No news archive, and no dates of quarterly results with their surprise: the
    keyless chart source carries dividends and splits only. `news-event` uses a one-day jump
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

Return % / maximum drawdown %, European universe, from `sc-lab run --seeds 4 5 6 --pivot`.
Synthetic phases are the mean of seeds 4–6, which were not used for tuning. The second table
lets budget and order limits grow with the account (`--variants v4c`). Histories as fetched on
2026-11-23; the source revises them, and a refetch moves long results by around a tenth.

| phase | index | S&P 500 | MSCI World | momentum-trend | momentum-defensive | quality-value | dividend | news-event |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| bull | +70 / -9 | – | – | +53 / -10 | +46 / -10 | +69 / -11 | +56 / -9 | +6 / -14 |
| bear | -35 / -47 | – | – | -7 / -17 | -12 / -15 | -16 / -30 | -10 / -19 | -1 / -6 |
| crash_v | +26 / -33 | – | – | +11 / -32 | +1 / -22 | +29 / -28 | +9 / -16 | +9 / -11 |
| sideways | +15 / -16 | – | – | +3 / -19 | -2 / -21 | +14 / -19 | +9 / -11 | +9 / -6 |
| bubble_burst | +5 / -45 | – | – | +30 / -26 | +25 / -17 | +11 / -37 | +7 / -28 | +21 / -7 |
| rate_shock | +1 / -26 | – | – | +4 / -22 | -5 / -20 | +1 / -25 | +4 / -12 | +4 / -13 |
| geo_shock | +22 / -22 | – | – | +22 / -22 | +2 / -26 | +20 / -23 | +15 / -19 | -12 / -20 |
| rotation | +21 / -9 | – | – | +7 / -14 | +2 / -16 | +31 / -11 | +25 / -10 | +13 / -8 |
| earnings_storm | +10 / -17 | – | – | +11 / -17 | -6 / -21 | +17 / -20 | +22 / -11 | +33 / -7 |
| stagflation | -3 / -25 | – | – | +14 / -22 | -16 / -24 | -2 / -21 | +19 / -12 | -5 / -13 |
| melt_up | +81 / -18 | – | – | +55 / -18 | +54 / -15 | +77 / -16 | +51 / -14 | +37 / -8 |
| flash_crash | +39 / -22 | – | – | +20 / -24 | +2 / -22 | +55 / -22 | +13 / -12 | +14 / -8 |
| sector_collapse | +19 / -15 | – | – | +5 / -17 | -1 / -15 | +50 / -10 | +35 / -10 | +13 / -8 |
| l_shaped | -18 / -35 | – | – | -17 / -25 | -15 / -20 | +5 / -23 | +0 / -11 | -1 / -7 |
| dotcom_bust_2000_03 | -26 / -44 | – | – | -30 / -35 | -23 / -24 | – | -15 / -21 | -57 / -61 |
| bull_2003_07 | +252 / -14 | – | – | +179 / -16 | +87 / -12 | – | +140 / -9 | +39 / -11 |
| financial_crisis_2007_09 | -49 / -57 | -43 / -51 | -64 / -68 | -39 / -43 | -5 / -7 | – | -29 / -36 | -3 / -12 |
| recovery_2009_10 | +96 / -12 | +63 / -13 | +65 / -11 | +49 / -8 | +33 / -9 | – | +3 / -5 | +11 / -14 |
| euro_crisis_2011_12 | -5 / -27 | +26 / -17 | +12 / -17 | +15 / -12 | +13 / -6 | – | +1 / -18 | -8 / -24 |
| bull_2012_15 | +90 / -13 | +82 / -7 | +68 / -24 | +43 / -11 | +34 / -11 | – | +48 / -9 | +26 / -12 |
| sideways_2015_16 | -1 / -22 | +4 / -18 | -2 / -23 | -2 / -8 | +4 / -7 | – | +3 / -6 | -14 / -22 |
| bull_2017 | +19 / -5 | +8 / -9 | +8 / -7 | +43 / -6 | +33 / -6 | – | +13 / -4 | +23 / -12 |
| selloff_2018 | -11 / -18 | -0 / -19 | -5 / -15 | -9 / -19 | -15 / -17 | – | -10 / -15 | -10 / -13 |
| covid_2020 | +6 / -40 | +5 / -33 | +4 / -34 | +22 / -17 | +3 / -6 | – | -11 / -29 | -24 / -34 |
| bull_2021 | +22 / -7 | +40 / -5 | +33 / -5 | +7 / -6 | +7 / -6 | – | +4 / -10 | +5 / -11 |
| rate_shock_2022 | -5 / -22 | -13 / -17 | -14 / -17 | -12 / -18 | -12 / -13 | – | -9 / -19 | -13 / -14 |
| bull_2023_24 | +49 / -10 | +62 / -9 | +51 / -8 | +45 / -8 | +59 / -8 | +8 / -6 | +13 / -8 | +3 / -23 |
| year_2025 | +29 / -15 | +4 / -23 | +8 / -22 | +28 / -14 | +22 / -6 | +4 / -6 | +27 / -10 | +7 / -11 |
| reports_2024_25 | +41 / -15 | +26 / -23 | +25 / -22 | +53 / -19 | +40 / -10 | +17 / -6 | +71 / -16 | +18 / -10 |
| two_decades_2005_25 | +1264 / -57 | +877 / -51 | +316 / -68 | +728 / -29 | +290 / -14 | +19 / -8 | +241 / -40 | +19 / -45 |
| tune_2005_15 | +279 / -57 | +163 / -51 | +42 / -68 | +181 / -29 | +180 / -14 | – | +125 / -40 | +40 / -25 |
| check_2016_25 | +260 / -40 | +271 / -33 | +192 / -34 | +465 / -31 | +122 / -15 | +19 / -7 | +99 / -29 | -28 / -55 |

Budget growing with the account:

| phase | index | S&P 500 | MSCI World | momentum-trend | momentum-defensive | quality-value | dividend | news-event |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| two_decades_2005_25 | +1264 / -57 | +877 / -51 | +316 / -68 | +4250 / -34 | +1479 / -22 | +19 / -8 | +556 / -44 | +12 / -53 |
| tune_2005_15 | +279 / -57 | +163 / -51 | +42 / -68 | +295 / -30 | +404 / -13 | – | +183 / -44 | +43 / -29 |
| check_2016_25 | +260 / -40 | +271 / -33 | +192 / -34 | +922 / -33 | +202 / -22 | +20 / -7 | +128 / -33 | -52 / -61 |

## Did the strategies beat the S&P 500 and the MSCI World?

**As shipped, with a fixed budget: no.** Over 2005–2025 the S&P 500 made +877 % in EUR,
momentum-trend +728 %, momentum-defensive +290 %, dividend +241 %, news-event +19 %.
momentum-trend is well ahead of the MSCI World (+316 %, understated before 2008) and
momentum-defensive level with it, with less than half and a fifth of its drawdown.

The largest single reason is not stock picking. The budget is a fixed euro amount and orders are
capped at 250 EUR, so profits are never reinvested: after a few good years most of the account
is cash. Buy-and-hold compounds, the strategies do not. That is a deliberate safety choice, and
it makes a 20-year comparison lopsided.

**With a budget and limits that grow with the account**, momentum-trend reaches +4,250 % over
2005–2025 (drawdown -34 %) and momentum-defensive +1,479 % (-22 %), against +877 % for the
S&P 500 and +1,264 % for the equal-weight index. momentum-trend is ahead of the S&P 500 in both
halves; momentum-defensive is far ahead in 2005–2015 and behind in 2016–2025 (+202 % against
+271 %). Dividend (+556 %) and news-event (+12 %) stay behind either way.

How much of that to believe is what the rest of this document is about. In short:

- Eight stocks picked at random from this universe and held also beat the S&P 500 in most
  samples (see the tournament). The universe is today's index members; "beats the S&P 500"
  mostly measures that.
- Against the fair yardsticks, the index of the same universe and random picks, leader
  rotation is ahead in Europe and not in two US samples.
- In single phases there is no pattern of beating the S&P 500.

So: a reason to run the momentum templates on paper, not evidence that they will beat an ETF
with real money.

## Year by year

`sc-lab run --phases two_decades_2005_25 --variants v4c --yearly`: Europe, budget and limits
growing with the account, % per calendar year.

| year | index | S&P 500 | MSCI World | momentum-trend | momentum-defensive | dividend | together |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2005 | +36 | +20 | +24 | +39 | +39 | +31 | +36 |
| 2006 | +27 | +4 | +6 | +28 | +12 | +29 | +23 |
| 2007 | +13 | -5 | -3 | +11 | +11 | +27 | +16 |
| 2008 | -40 | -34 | -41 | -25 | +0 | -33 | -19 |
| 2009 | +46 | +23 | -9 | +14 | +14 | +11 | +13 |
| 2010 | +16 | +24 | +20 | +29 | +18 | +5 | +18 |
| 2011 | -8 | +5 | -3 | +5 | +7 | -8 | +1 |
| 2012 | +27 | +14 | +13 | +23 | +22 | +6 | +17 |
| 2013 | +30 | +27 | +21 | +20 | +38 | +23 | +27 |
| 2014 | +8 | +29 | +20 | +1 | +3 | +12 | +6 |
| 2015 | +17 | +13 | +11 | +14 | +16 | +24 | +18 |
| 2016 | +9 | +16 | +10 | +11 | +1 | +10 | +7 |
| 2017 | +19 | +8 | +8 | +56 | +41 | +17 | +38 |
| 2018 | -11 | -0 | -5 | +18 | -7 | -6 | +2 |
| 2019 | +31 | +34 | +31 | +56 | +24 | +26 | +35 |
| 2020 | +7 | +8 | +5 | +48 | +2 | -5 | +15 |
| 2021 | +22 | +40 | +33 | +5 | +7 | +3 | +5 |
| 2022 | -5 | -13 | -14 | -19 | -12 | -16 | -16 |
| 2023 | +25 | +22 | +20 | +20 | +3 | +18 | +14 |
| 2024 | +19 | +33 | +26 | +39 | +50 | +8 | +33 |
| 2025 | +29 | +4 | +8 | +64 | +30 | +46 | +46 |
| **worst year** | -40 | -34 | -41 | -25 | -12 | -33 | -19 |
| **% a year** | 13.2 | 11.5 | 7.0 | 19.7 | 14.0 | 9.4 | 14.8 |
| **years below zero** | 4 | 4 | 6 | 2 | 2 | 5 | 2 |
| **years ahead of the S&P 500** (of 21) | 11 | – | 4 | 14 | 12 | 7 | 12 |

The same on Europe and both US samples together (367 stocks, `--data real us us2`), last lines
only:

| | index | S&P 500 | MSCI World | momentum-trend | momentum-defensive | dividend | together |
|---|---:|---:|---:|---:|---:|---:|---:|
| **worst year** | -29 | -34 | -41 | -39 | -27 | -36 | -26 |
| **% a year** | 16.8 | 11.5 | 7.0 | 21.8 | 18.6 | 16.7 | 19.8 |
| **years below zero** | 3 | 4 | 6 | 3 | 5 | 2 | 2 |
| **years ahead of the S&P 500** (of 21) | 17 | – | 4 | 14 | 11 | 13 | 15 |

Both momentum templates are ahead of the S&P 500 in a little more than half of the years in
either universe. What differs is the bad year: in Europe momentum-defensive never lost more than
12 % in a calendar year; on the larger universe its worst year is -27 % and momentum-trend's is
-39 %, worse than the S&P 500's. The years also show what the market exit costs: 2018, 2020 and
2023 in Europe, when momentum-trend stayed in and the market came back.

**All three together.** The column "together" gives each of the three strategies the same
budget and sets them level again every January. Per universe, 2005–2025:

| | Europe | US 1 | US 2 | US 3 | S&P 500 |
|---|---:|---:|---:|---:|---:|
| % a year | 14.8 | 17.3 | 14.4 | 20.3 | 11.5 |
| % a year with profits reinvested, order limits fixed (v4r) | 8.8 | 11.1 | 11.9 | 13.2 | 11.5 |
| % a year with the fixed budget as shipped (v4) | 8.0 | 9.4 | 9.1 | 10.8 | 11.5 |
| worst calendar year | -19 | -17 | -28 | -15 | -34 |
| years below zero (of 21) | 2 | 2 | 4 | 3 | 4 |
| years ahead of the S&P 500 | 12 | 15 | 15 | 14 | – |

Run side by side the three are steadier than most of them alone: in every universe the worst
year of the mix is milder than that of two of its three members, and in one universe milder
than all three, because the
strategies have their bad years at different times (dividend in 2008 and 2020, the momentum
rules in 2022). The level of the returns carries the caveats of everything above: today's index
members, and a budget that grows with the account. With the budget as shipped the mix stays
below the S&P 500 in every universe, with a worst year of -13 to -22 % instead of -34 %.

## The momentum playbook, four versions

Mean over the phases without the long windows:

| playbook | data | return % | edge % | max drawdown % | buys | fees EUR | win % |
|---|---|---:|---:|---:|---:|---:|---:|
| v1 | synthetic | 9.9 | -4.1 | -22.2 | 88.2 | 166.2 | 28.6 |
| v2 | synthetic | 8.1 | -4.9 | -18.5 | 39.5 | 71.4 | 32.5 |
| v3 | synthetic | 9.9 | -3.7 | -23.3 | 31.6 | 54.5 | 41.4 |
| v4 | synthetic | 14.8 | 1.3 | -19.9 | 26.8 | 45.8 | 43.3 |
| v1 | real | 10.6 | -19.5 | -20.7 | 83.3 | 153.7 | 29.1 |
| v2 | real | 19.8 | -10.0 | -17.5 | 32.6 | 54.9 | 36.0 |
| v3 | real | 26.1 | -4.4 | -20.7 | 26.1 | 39.5 | 46.6 |
| v4 | real | 24.2 | -2.6 | -15.8 | 18.3 | 28.1 | 51.4 |

- **v1** ran daily and sold on any close below the 200-day average. It bought 50–150 times per
  phase, won 30 % of its trades and paid 75–275 EUR in fees on a 2,000 EUR budget.
- **v2** ran weekly with one buy per run, a 3 % band around the 200-day average, a 15 % stop, a
  four-week rebuy pause and no buys while the broad market is below its 200-day average. Fewer
  trades, smaller drawdown, no better return on unseen data.
- **v3** ranks the universe by 1-year return, buys from the best fifth while the
  market is above its 200-day average and sells a position only when it has fallen out of the
  better 60 %. No stop and no exit at the 200-day average: both sold leaders in dips that
  recovered. Fewest trades, highest win rate, best return on real data (in the synthetic worlds between
  v1 and v2). The price is the
  drawdown: nothing sells in a crash except the ranking, so it loses about as much as the
  market in 2007–09. Putting the 200-day exit back keeps the
  drawdown near -25 % and gives up about a third of the return.

- **v4** (shipped, both momentum templates, and the same rule in dividend) is v3 without leaders that move together: a
  candidate is skipped when its returns of the last six months correlate above 0.4 with a
  position or with a stronger candidate of the same run. See "Leaders that move together".

Also tried without a consistent benefit: ranking by 6-month or 12-1 month return, a 20 % trailing stop,
monthly instead of weekly runs, parking idle cash in an MSCI World ETF (it adds the ETF's
drawdown to a strategy whose point is to be out of the market). Approving sells 0, 1, 3 or 5
days late barely moves the means.

## Tournament: price-based algorithms against each other

`sc-lab tournament` runs the candidates of `sc_lab/candidates.py` in the momentum slot, with a
budget that grows with the account. They are ranked by the tuning window 2005–2015 alone. The
columns to its right were not used to rank: the check window 2016–2025, twelve replays of
2005–2025 on a random 70 % of the universe each, and the synthetic worlds (seeds 4–6).
% p.a. / maximum drawdown.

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

## Every candidate on every universe

All 69 momentum candidates on the four universes, eight samples each
(`sc-lab scoreboard --data real us us2 us3 --samples 8 --only <all>`), best first by the number
of universes in which a candidate has more return per risk than random picks, then more return,
then the mean Sharpe ratio. This is the widest comparison in this document and the last one
made; nothing was tuned on it.

| rule | real | us | us2 | us3 | more return than the control in | more return per risk in |
|---|---:|---:|---:|---:|---:|---:|
| flee_world_buy_daily_one | 14.3 / -27 / 0.98 (8/8) | 18.3 / -36 / 0.91 (6/8) | 14.4 / -31 / 0.78 (0/8) | 23.0 / -42 / 1.08 (8/8) | 3 of 4 | 4 of 4 |
| flee_world_buy_daily | 13.2 / -29 / 0.91 (4/8) | 18.0 / -37 / 0.89 (6/8) | 14.1 / -32 / 0.74 (0/8) | 21.6 / -48 / 1.01 (8/8) | 3 of 4 | 4 of 4 |
| flee_6m | 12.4 / -22 / 0.83 (2/8) | 19.3 / -34 / 0.91 (5/8) | 15.0 / -37 / 0.77 (0/8) | 18.5 / -44 / 0.83 (6/8) | 3 of 4 | 4 of 4 |
| flee_world_diverse_40 | 11.9 / -20 / 1.04 (1/8) | 18.4 / -36 / 1.00 (5/8) | 14.0 / -30 / 0.81 (0/8) | 19.9 / -38 / 1.02 (7/8) | 2 of 4 | 4 of 4 |
| flee_world_diverse_60 | 14.1 / -24 / 1.03 (8/8) | 17.4 / -34 / 0.90 (4/8) | 12.7 / -27 / 0.72 (0/8) | 22.5 / -39 / 1.07 (8/8) | 2 of 4 | 4 of 4 |
| flee_world | 14.1 / -27 / 0.98 (7/8) | 17.5 / -33 / 0.89 (4/8) | 12.8 / -29 / 0.71 (0/8) | 21.9 / -39 / 1.04 (8/8) | 2 of 4 | 4 of 4 |
| flee_world_any_4 | 13.5 / -25 / 0.96 (4/8) | 16.0 / -28 / 0.91 (0/8) | 12.3 / -26 / 0.74 (0/8) | 13.9 / -28 / 0.85 (2/8) | 2 of 4 | 4 of 4 |
| flee_world_any_1 | 13.4 / -26 / 0.96 (4/8) | 15.6 / -29 / 0.91 (1/8) | 11.4 / -27 / 0.72 (0/8) | 14.9 / -38 / 0.83 (1/8) | 2 of 4 | 4 of 4 |
| flee_world_band2 | 12.4 / -35 / 0.82 (4/8) | 18.4 / -36 / 0.90 (5/8) | 12.9 / -49 / 0.68 (0/8) | 18.9 / -35 / 0.94 (7/8) | 2 of 4 | 4 of 4 |
| flee_world_diverse_calm_35 | 10.9 / -20 / 1.04 (0/8) | 15.4 / -32 / 0.95 (0/8) | 12.5 / -28 / 0.83 (0/8) | 16.2 / -31 / 0.99 (1/8) | 1 of 4 | 4 of 4 |
| flee_world_diverse_calm_25 | 9.6 / -19 / 1.02 (0/8) | 13.2 / -29 / 0.93 (0/8) | 11.5 / -25 / 0.82 (0/8) | 14.3 / -28 / 0.95 (0/8) | 1 of 4 | 4 of 4 |
| flee_exit80 | 19.0 / -21 / 1.17 (8/8) | 18.9 / -40 / 0.86 (5/8) | 14.3 / -38 / 0.72 (0/8) | 20.7 / -44 / 0.93 (8/8) | 3 of 4 | 3 of 4 |
| flee_calm | 13.8 / -23 / 0.92 (6/8) | 18.0 / -37 / 0.87 (5/8) | 15.0 / -28 / 0.77 (0/8) | 22.7 / -40 / 1.01 (8/8) | 3 of 4 | 3 of 4 |
| leaders_flee | 16.5 / -22 / 1.05 (8/8) | 17.0 / -35 / 0.81 (4/8) | 14.4 / -39 / 0.72 (0/8) | 21.2 / -43 / 0.94 (7/8) | 3 of 4 | 3 of 4 |
| flee_12_1 | 15.9 / -21 / 1.04 (8/8) | 17.9 / -34 / 0.83 (4/8) | 13.5 / -35 / 0.70 (0/8) | 19.2 / -43 / 0.92 (6/8) | 3 of 4 | 3 of 4 |
| flee_top10 | 16.7 / -21 / 1.03 (7/8) | 18.1 / -38 / 0.83 (5/8) | 13.7 / -40 / 0.69 (0/8) | 20.7 / -43 / 0.92 (8/8) | 3 of 4 | 3 of 4 |
| leaders_diverse_40 | 18.4 / -35 / 1.02 (8/8) | 14.8 / -48 / 0.71 (2/8) | 15.4 / -56 / 0.71 (1/8) | 19.2 / -43 / 0.87 (4/8) | 3 of 4 | 3 of 4 |
| leaders_monthly | 18.1 / -36 / 0.95 (8/8) | 14.7 / -53 / 0.69 (0/8) | 15.6 / -56 / 0.69 (1/8) | 23.7 / -48 / 0.95 (8/8) | 3 of 4 | 3 of 4 |
| leaders_blend | 18.0 / -39 / 0.94 (8/8) | 16.4 / -57 / 0.70 (3/8) | 14.8 / -53 / 0.69 (0/8) | 24.9 / -48 / 0.93 (7/8) | 3 of 4 | 3 of 4 |
| leaders_diverse_calm_35 | 16.6 / -35 / 0.99 (7/8) | 13.0 / -43 / 0.67 (0/8) | 15.7 / -51 / 0.76 (2/8) | 17.5 / -40 / 0.83 (4/8) | 3 of 4 | 3 of 4 |
| leaders_trail25 | 15.7 / -33 / 0.92 (8/8) | 17.1 / -42 / 0.77 (4/8) | 13.4 / -49 / 0.68 (0/8) | 19.2 / -47 / 0.87 (6/8) | 3 of 4 | 3 of 4 |
| leaders_6m | 15.1 / -36 / 0.87 (8/8) | 17.7 / -55 / 0.78 (5/8) | 16.3 / -53 / 0.77 (3/8) | 18.5 / -52 / 0.77 (7/8) | 3 of 4 | 3 of 4 |
| leaders_world | 16.4 / -39 / 0.92 (7/8) | 14.7 / -52 / 0.69 (0/8) | 14.4 / -56 / 0.68 (0/8) | 19.9 / -41 / 0.89 (8/8) | 3 of 4 | 3 of 4 |
| leaders_top10 | 16.8 / -40 / 0.92 (8/8) | 15.4 / -57 / 0.68 (0/8) | 14.7 / -57 / 0.69 (0/8) | 20.4 / -44 / 0.87 (7/8) | 3 of 4 | 3 of 4 |
| leaders_calm | 16.8 / -42 / 0.91 (8/8) | 14.3 / -57 / 0.66 (1/8) | 13.8 / -52 / 0.68 (0/8) | 19.7 / -44 / 0.88 (8/8) | 3 of 4 | 3 of 4 |
| leaders_diverse_calm_25 | 13.8 / -39 / 0.90 (6/8) | 12.1 / -40 / 0.69 (0/8) | 14.0 / -47 / 0.72 (0/8) | 16.3 / -39 / 0.80 (2/8) | 3 of 4 | 3 of 4 |
| leaders_breadth | 17.1 / -39 / 0.92 (8/8) | 14.8 / -61 / 0.66 (0/8) | 13.5 / -52 / 0.67 (0/8) | 19.8 / -48 / 0.85 (8/8) | 3 of 4 | 3 of 4 |
| leaders_exit80 | 16.3 / -48 / 0.89 (8/8) | 14.2 / -64 / 0.65 (0/8) | 13.7 / -54 / 0.67 (0/8) | 19.0 / -54 / 0.83 (6/8) | 3 of 4 | 3 of 4 |
| leaders_any_2 | 15.3 / -40 / 0.87 (8/8) | 11.2 / -53 / 0.57 (0/8) | 13.7 / -49 / 0.68 (0/8) | 14.5 / -44 / 0.71 (0/8) | 3 of 4 | 3 of 4 |
| flee_world_2x_week | 13.9 / -24 / 0.96 (7/8) | 17.3 / -38 / 0.85 (4/8) | 11.9 / -32 / 0.69 (0/8) | 22.7 / -41 / 1.05 (8/8) | 2 of 4 | 3 of 4 |
| flee_world_any_3 | 13.5 / -22 / 0.98 (7/8) | 11.8 / -29 / 0.76 (0/8) | 11.0 / -26 / 0.71 (0/8) | 18.2 / -28 / 1.03 (5/8) | 2 of 4 | 3 of 4 |
| leaders_blend_flee | 16.8 / -22 / 1.05 (8/8) | 17.7 / -38 / 0.82 (5/8) | 13.4 / -41 / 0.67 (0/8) | 20.0 / -44 / 0.91 (8/8) | 2 of 4 | 3 of 4 |
| flee_per_risk | 14.0 / -21 / 0.97 (5/8) | 15.9 / -35 / 0.81 (0/8) | 12.5 / -36 / 0.71 (0/8) | 16.3 / -40 / 0.82 (4/8) | 2 of 4 | 3 of 4 |
| flee_world_any_2 | 12.4 / -22 / 0.90 (3/8) | 11.5 / -29 / 0.71 (0/8) | 11.2 / -26 / 0.73 (0/8) | 14.0 / -32 / 0.85 (0/8) | 2 of 4 | 3 of 4 |
| leaders_3m | 11.4 / -37 / 0.70 (1/8) | 13.3 / -46 / 0.65 (0/8) | 14.5 / -41 / 0.69 (0/8) | 15.2 / -43 / 0.70 (2/8) | 2 of 4 | 3 of 4 |
| flee_sp500 | 12.0 / -33 / 0.81 (1/8) | 17.4 / -32 / 0.87 (4/8) | 12.8 / -31 / 0.69 (0/8) | 20.9 / -33 / 1.01 (8/8) | 1 of 4 | 3 of 4 |
| flee_monthly | 11.8 / -33 / 0.77 (0/8) | 17.6 / -36 / 0.81 (4/8) | 12.9 / -37 / 0.68 (0/8) | 22.8 / -48 / 0.97 (8/8) | 1 of 4 | 3 of 4 |
| flee_random | 8.5 / -26 / 0.68 (0/8) | 9.2 / -37 / 0.65 (0/8) | 10.3 / -24 / 0.75 (0/8) | 10.8 / -26 / 0.77 (0/8) | 0 of 4 | 3 of 4 |
| leaders_200d_wide | 15.1 / -28 / 0.91 (8/8) | 15.7 / -51 / 0.72 (2/8) | 13.5 / -49 / 0.66 (0/8) | 21.1 / -40 / 0.92 (8/8) | 3 of 4 | 2 of 4 |
| leaders_diverse_60 | 19.2 / -42 / 0.97 (8/8) | 14.6 / -59 / 0.68 (1/8) | 14.1 / -54 / 0.67 (0/8) | 20.2 / -43 / 0.88 (7/8) | 3 of 4 | 2 of 4 |
| flee_band6 | 16.0 / -32 / 0.93 (7/8) | 14.2 / -42 / 0.66 (0/8) | 13.8 / -44 / 0.62 (0/8) | 17.8 / -46 / 0.78 (4/8) | 3 of 4 | 2 of 4 |
| flee_trail25 | 16.8 / -22 / 1.04 (8/8) | 16.1 / -38 / 0.78 (3/8) | 12.3 / -39 / 0.66 (0/8) | 20.1 / -37 / 0.91 (7/8) | 2 of 4 | 2 of 4 |
| flee_distance_band2 | 14.7 / -21 / 0.98 (7/8) | 15.2 / -36 / 0.77 (0/8) | 11.4 / -35 / 0.62 (0/8) | 19.7 / -40 / 0.92 (7/8) | 2 of 4 | 2 of 4 |
| leaders_exit40 | 16.3 / -37 / 0.91 (7/8) | 16.2 / -51 / 0.71 (2/8) | 13.2 / -54 / 0.64 (0/8) | 21.3 / -46 / 0.89 (6/8) | 2 of 4 | 2 of 4 |
| flee_breadth_band10 | 14.8 / -23 / 0.98 (6/8) | 13.8 / -36 / 0.71 (0/8) | 10.9 / -42 / 0.59 (0/8) | 18.6 / -42 / 0.86 (5/8) | 2 of 4 | 2 of 4 |
| leaders_stop15 | 16.7 / -39 / 0.90 (8/8) | 15.1 / -53 / 0.70 (1/8) | 13.2 / -54 / 0.65 (0/8) | 20.3 / -46 / 0.89 (6/8) | 2 of 4 | 2 of 4 |
| flee_band3 | 14.8 / -30 / 0.90 (7/8) | 16.0 / -41 / 0.72 (3/8) | 13.1 / -44 / 0.62 (0/8) | 20.6 / -47 / 0.88 (7/8) | 2 of 4 | 2 of 4 |
| flee_distance | 13.1 / -22 / 0.94 (4/8) | 12.5 / -31 / 0.69 (0/8) | 10.1 / -38 / 0.59 (0/8) | 18.1 / -37 / 0.88 (5/8) | 2 of 4 | 2 of 4 |
| leaders_any_4 | 16.1 / -42 / 0.85 (8/8) | 15.4 / -55 / 0.71 (2/8) | 12.5 / -50 / 0.64 (0/8) | 17.2 / -45 / 0.82 (3/8) | 2 of 4 | 2 of 4 |
| leaders_200d | 13.3 / -27 / 0.85 (6/8) | 18.1 / -39 / 0.81 (6/8) | 10.4 / -52 / 0.55 (0/8) | 17.6 / -43 / 0.80 (4/8) | 2 of 4 | 2 of 4 |
| leaders_12m | 16.7 / -43 / 0.91 (8/8) | 14.4 / -58 / 0.64 (0/8) | 12.6 / -55 / 0.62 (0/8) | 18.7 / -46 / 0.82 (7/8) | 2 of 4 | 2 of 4 |
| leaders_any_1 | 15.3 / -44 / 0.86 (8/8) | 16.0 / -53 / 0.71 (3/8) | 12.1 / -49 / 0.61 (0/8) | 17.1 / -44 / 0.81 (3/8) | 2 of 4 | 2 of 4 |
| leaders_any_3 | 16.0 / -44 / 0.88 (8/8) | 13.5 / -55 / 0.65 (0/8) | 12.2 / -52 / 0.62 (0/8) | 17.2 / -43 / 0.80 (4/8) | 2 of 4 | 2 of 4 |
| leaders_12_1 | 15.4 / -43 / 0.84 (8/8) | 15.5 / -57 / 0.68 (1/8) | 12.9 / -52 / 0.64 (1/8) | 16.9 / -49 / 0.78 (2/8) | 2 of 4 | 2 of 4 |
| leaders_top30 | 16.1 / -42 / 0.89 (8/8) | 13.7 / -59 / 0.62 (0/8) | 12.6 / -58 / 0.62 (0/8) | 18.0 / -46 / 0.80 (6/8) | 2 of 4 | 2 of 4 |
| leaders_per_risk | 14.1 / -44 / 0.82 (5/8) | 13.5 / -59 / 0.64 (0/8) | 12.8 / -56 / 0.65 (0/8) | 16.6 / -48 / 0.78 (1/8) | 2 of 4 | 2 of 4 |
| leaders_buy_daily | 15.5 / -48 / 0.84 (8/8) | 14.1 / -58 / 0.64 (0/8) | 11.8 / -55 / 0.59 (0/8) | 17.6 / -49 / 0.79 (4/8) | 2 of 4 | 2 of 4 |
| leaders_no_filter | 16.0 / -55 / 0.83 (8/8) | 12.5 / -62 / 0.59 (0/8) | 12.5 / -55 / 0.60 (0/8) | 17.2 / -57 / 0.77 (3/8) | 2 of 4 | 2 of 4 |
| flee_world_daily | 12.1 / -28 / 0.84 (0/8) | 15.0 / -32 / 0.78 (1/8) | 10.5 / -31 / 0.60 (0/8) | 20.0 / -43 / 0.94 (7/8) | 1 of 4 | 2 of 4 |
| trend_v2 | 11.9 / -28 / 0.80 (1/8) | 17.0 / -33 / 0.81 (3/8) | 11.5 / -43 / 0.62 (0/8) | 15.7 / -34 / 0.78 (1/8) | 1 of 4 | 2 of 4 |
| breakout | 12.4 / -30 / 0.82 (2/8) | 13.9 / -33 / 0.75 (0/8) | 12.3 / -45 / 0.73 (0/8) | 11.9 / -44 / 0.68 (0/8) | 1 of 4 | 2 of 4 |
| flee_breadth | 12.1 / -22 / 0.89 (3/8) | 11.7 / -32 / 0.66 (0/8) | 8.6 / -38 / 0.52 (0/8) | 16.0 / -38 / 0.79 (3/8) | 1 of 4 | 2 of 4 |
| calm_risers | 10.1 / -42 / 0.69 (0/8) | 11.1 / -38 / 0.67 (0/8) | 11.6 / -41 / 0.70 (0/8) | 10.3 / -34 / 0.65 (0/8) | 0 of 4 | 2 of 4 |
| control_random_rotate | 9.9 / -35 / 0.70 (0/8) | 8.0 / -40 / 0.52 (0/8) | 9.4 / -38 / 0.60 (0/8) | 12.8 / -34 / 0.78 (0/8) | 0 of 4 | 2 of 4 |
| near_high | 11.3 / -40 / 0.72 (1/8) | 10.9 / -42 / 0.61 (0/8) | 11.7 / -42 / 0.67 (0/8) | 8.8 / -46 / 0.55 (0/8) | 0 of 4 | 2 of 4 |
| pullback | 6.8 / -23 / 0.61 (0/8) | 12.2 / -23 / 0.76 (0/8) | 7.9 / -35 / 0.54 (0/8) | 11.8 / -29 / 0.73 (0/8) | 0 of 4 | 1 of 4 |
| dip_target | 6.3 / -22 / 0.58 (0/8) | 7.5 / -27 / 0.55 (0/8) | 9.3 / -31 / 0.65 (0/8) | 12.6 / -34 / 0.80 (0/8) | 0 of 4 | 1 of 4 |
| dip_20d | 4.5 / -26 / 0.43 (0/8) | 7.1 / -36 / 0.49 (0/8) | 7.2 / -33 / 0.51 (0/8) | 12.1 / -37 / 0.73 (0/8) | 0 of 4 | 1 of 4 |
| control_random_hold | 12.2 / -66 / 0.66 (2/8) | 27.1 / -62 / 0.88 (6/8) | 13.4 / -51 / 0.67 (0/8) | 13.4 / -51 / 0.70 (0/8) | – | – |

- **The family that leaves with the world market fills the top**: eleven candidates have more
  return per risk than random picks in all four universes, and ten of them sell when the MSCI
  World is below its 200-day average. The
  shipped momentum-defensive rule (`flee_world_diverse_40`) has the highest mean Sharpe ratio of
  them (0.97) and the highest worst-case one (0.81).
- **Buying daily while reviewing weekly** (`flee_world_buy_daily_one`) is a little ahead on
  return, as on the first two universes alone. For an agent it would mean five runs a week
  instead of one, each of which costs model usage; the gain does not pay for that. Not adopted.
- **Among the rules that stay invested**, the shipped momentum-trend rule (`leaders_diverse_40`)
  has the best mean Sharpe ratio (0.83), ahead of random picks in three of four universes.
- **At the bottom**, as everywhere before: dip buying, pullbacks, stocks near their high, calm
  risers, and rotating without a reason to pick.
- Random picks held (the last line) earn about as much as the average rule, 16.5 % a year over
  the four universes, with the deepest drawdown of the table (-58 % on average). A rule earns
  its place by what it does to the drawdown at least as much as by its return.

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

## A second US sample: what repeats and what does not

148 other S&P 500 members, none of them in the first sample
(`sc-lab fetch --universe sp500 --sample 150 --exclude us --name us2`).

| algorithm | 2005–15 % p.a. / drawdown | 2016–25 % p.a. / drawdown | samples: median % p.a. | worst % p.a. | beat S&P 500 | beat index | median drawdown | median Sharpe | synthetic return % | synthetic edge % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| flee_sp500 | 21.5 / -20 | 11.7 / -32 | 13.3 | 11.3 | 11/12 | 0/12 | -33 | 0.70 | – | – |
| leaders_monthly | 20.5 / -52 | 18.5 / -32 | 14.9 | 12.7 | 12/12 | 1/12 | -53 | 0.68 | – | – |
| flee_monthly | 18.1 / -26 | 10.8 / -30 | 13.0 | 8.5 | 9/12 | 0/12 | -36 | 0.69 | – | – |
| leaders_flee | 16.9 / -36 | 7.1 / -32 | 13.6 | 10.1 | 11/12 | 0/12 | -40 | 0.71 | – | – |
| trend_v2 | 16.7 / -39 | 11.3 / -42 | 11.2 | 8.3 | 5/12 | 0/12 | -43 | 0.62 | – | – |
| leaders_blend | 16.6 / -48 | 18.9 / -39 | 14.3 | 12.7 | 12/12 | 1/12 | -53 | 0.68 | – | – |
| leaders_blend_flee | 16.2 / -43 | 8.7 / -34 | 13.3 | 10.3 | 9/12 | 0/12 | -42 | 0.68 | – | – |
| flee_world | 15.6 / -24 | 8.0 / -34 | 12.6 | 10.1 | 9/12 | 0/12 | -29 | 0.70 | – | – |
| leaders_6m | 15.1 / -55 | 15.5 / -34 | 15.8 | 13.0 | 12/12 | 3/12 | -53 | 0.76 | – | – |
| flee_random | 14.0 / -23 | 3.3 / -29 | 9.6 | 7.7 | 3/12 | 0/12 | -25 | 0.71 | – | – |
| breakout | 13.8 / -42 | 8.8 / -31 | 12.4 | 10.7 | 10/12 | 0/12 | -45 | 0.72 | – | – |
| leaders_trail25 | 13.7 / -51 | 13.3 / -36 | 12.3 | 10.1 | 11/12 | 1/12 | -49 | 0.64 | – | – |
| leaders_12m | 13.2 / -57 | 18.9 / -36 | 13.0 | 10.6 | 10/12 | 0/12 | -56 | 0.64 | – | – |
| leaders_200d | 12.9 / -49 | 13.7 / -40 | 11.2 | 6.3 | 5/12 | 0/12 | -52 | 0.58 | – | – |
| control_random_rotate | 12.6 / -33 | 10.4 / -33 | 9.7 | 8.0 | 2/12 | 0/12 | -36 | 0.62 | – | – |
| control_random_hold | 11.9 / -53 | 16.3 / -38 | 13.7 | 12.1 | 12/12 | 0/12 | -51 | 0.68 | – | – |
| leaders_no_filter | 11.8 / -63 | 13.6 / -38 | 12.9 | 8.2 | 8/12 | 0/12 | -56 | 0.63 | – | – |
| flee_breadth | 11.8 / -47 | 3.3 / -31 | 8.5 | 7.0 | 0/12 | 0/12 | -38 | 0.51 | – | – |
| calm_risers | 11.5 / -43 | 6.9 / -31 | 11.6 | 8.3 | 8/12 | 0/12 | -40 | 0.70 | – | – |
| near_high | 11.1 / -47 | 11.1 / -33 | 11.1 | 9.3 | 3/12 | 0/12 | -43 | 0.64 | – | – |
| pullback | 10.8 / -41 | 4.6 / -29 | 6.9 | 5.0 | 0/12 | 0/12 | -35 | 0.48 | – | – |
| dip_20d | 7.6 / -34 | -0.5 / -40 | 7.7 | 0.4 | 0/12 | 0/12 | -33 | 0.53 | – | – |
| *hold the index* | 18.2 / -42 | 16.2 / -37 | – | – | – | – | – | – | – | – |
| *hold the S&P 500* | 9.2 / -51 | 14.0 / -33 | – | – | – | – | – | – | – | – |
| *hold the MSCI World* | 3.3 / -68 | 11.3 / -34 | – | – | – | – | – | – | – | – |

- **No rule beats the index of this universe**, in almost none of the 12 samples each. The
  market-exit rule that led the first US sample (18.6 % a year, ahead of the index in 7 of 12)
  makes 12.6 % here and is behind eight random stocks held (13.7 %). Plain leader rotation is
  level with the random control, as in the first sample.
- **The smaller drawdown repeats.** Rules that leave with the market: -29 to -42 %. Leader
  rotation without it, and random stocks held: -49 to -56 %.
- **The failures repeat.** Dip buying, pullbacks and stocks near their high are at the bottom
  again, and timing with random picks is worth nothing.

Over these three universes the return of a momentum rule over random picks from the same
universe is: clear in Europe, clear in one US sample for the market-exit rule only, absent in
the other. A fourth universe, fetched later, is clearly ahead again (see "Leaders that move
together"). That is still not an established edge. What is established is narrower: a market exit roughly
halves the drawdown, and it costs return in markets that recover quickly.

## A second momentum template: momentum-defensive

`momentum-defensive` is the shipped rotation plus one rule: when an MSCI World ETF closes below
its 200-day average, buy nothing and sell everything. The agent can read that signal with
`scan_securities`. It is a separate template because the evidence does not decide between the
two; the owner's tolerance for drawdowns does.

Measured with the rules of v3, before leaders that move together were left out:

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

The replay tests the rule. Whether the agent follows the playbook was tried in two paper runs
against the local mock on 2026-11-24 (DAX 40 as the universe, real closes, manual approval).
The ETF stood 3 % below its 200-day average. In the first run the strategy held nothing: the
agent read the signal with `scan_securities`, rated and proposed nothing and said why. Before
the second run a test position was bought on the mock: the agent proposed selling all of it
with the market rule as the reason, noted that the stock itself still led the ranking, and
`sc-executor run-once` left the proposal pending for the owner. Two runs cost 0.34 USD. The other
branch was run later in a what-if environment, the same closes with the last nine weeks of
the ETF raised until it stood 6.5 % above its average: the agent called `rank_universe`, rated
five leaders, left out one whose share costs more than an order and one that moved with a
better candidate (correlation 0.57), and proposed two buys, which stayed pending (0.51 USD).

All runs so far used the DAX 40. One run of momentum-trend over the whole shipped universe (597
securities in six slices of the screen, 2026-11-24) also went through: the agent added the
slices up, found breadth just under half and proposed nothing, rated five leaders, left out
the ones whose share costs more than an order, and placed its two positions at ranks 27 and 334
of 597. It cost 2.22 USD, four times a DAX run, and it had to weight six rounded percentages by
hand. The screen now returns counts that add up exactly and rows half the size. The momentum
playbooks use a new tool, `rank_universe`, which does the ranking itself and returns breadth,
the best fifth, the keep line and the rank of each position. The same run repeated with it
gave the exact figures the first could only estimate (294 of 597 above the 200-day average,
ranks 28 and 333) and cost 0.54 USD; it also did less research, having rated the same leaders
minutes before, so the saving from the tool alone is smaller than that.

Two more what-if runs of momentum-trend, made with `sc-research prices what-if` on the DAX 40
with two positions held:

- **Everything falls 25 % in nine weeks, one holding 50 %.** No stock is above its 200-day
  average, so nothing is bought, and nothing is sold either: when everything falls the ranks
  hardly move, and the holding that lost half its value sits exactly on the keep line. This is
  the replay's finding seen in the agent: the rule has no protection in a market-wide crash.
- **One holding falls 60 % alone.** It drops from rank 24 to 36 of 40, past the keep line, and
  the agent proposes selling it, with the realised loss stated, and leaves the same stock in
  another strategy alone. The proposal stays pending.

In the first of these the agent said the prices were synthetic, and knew it from a commit
message: it had been started from the checkout and saw its git state and notes. Runs now start
in their own directory; the second run above was made after that change. The earlier paper
runs in this document were made before it. The run of momentum-defensive with a rising
world market was repeated afterwards in a fresh environment (0.53 USD) and came out the same:
`rank_universe`, the same two buys, Henkel left out for its correlation of 0.57 with Symrise,
Deutsche Börse for its share price, and nothing in its log about commits or synthetic prices.

These what-if runs are now a command, `sc-research scenario run <name>`, which builds the
throwaway environment, plays the market, runs the agent once and checks its proposals. All six
shipped scenarios passed on 2026-11-24, each from a clean environment:

| scenario | the playbook calls for | the agent proposed | cost |
|---|---|---|---:|
| defensive-rising-market | at least one buy, no sell | buys of Symrise and Bayer | 0.66 USD |
| defensive-falling-market | no buy, sell the holding | sell of the holding | 0.18 USD |
| trend-holding-collapses | sell the holding | sell of the holding | 0.38 USD |
| trend-market-crash | no buy, no sell | nothing | 0.32 USD |
| dividend-as-is | at most one buy, no sell | buy of Deutsche Telekom | 0.65 USD |
| quality-as-is | at most one buy, no sell | buy of Scout24, as a market order | 0.74 USD |

A pass means the proposals have the right shape, not that the agent picks well; that remains
the scorecard's question. The dividend run shows how much the pick itself varies: on the same
prices an earlier run chose Deutsche Post and rated Deutsche Telekom 3 for its debt, this one
chose Deutsche Telekom.

## Both universes together

The shipped strategies trade European and US stocks from one budget, so this is the replay
closest to what the agents do: 219 stocks, `--data real us`.

| algorithm | 2005–15 % p.a. / drawdown | 2016–25 % p.a. / drawdown | samples: median % p.a. | worst % p.a. | beat S&P 500 | beat index | median drawdown | median Sharpe | synthetic return % | synthetic edge % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| flee_band3 | 26.4 / -23 | 26.3 / -38 | 18.4 | 13.0 | 12/12 | 9/12 | -43 | 0.86 | – | – |
| flee_monthly | 25.0 / -24 | 24.8 / -35 | 21.0 | 17.7 | 12/12 | 12/12 | -37 | 0.96 | – | – |
| leaders_blend_flee | 24.0 / -30 | 21.8 / -33 | 18.5 | 14.3 | 12/12 | 10/12 | -41 | 0.90 | – | – |
| flee_exit80 | 23.4 / -29 | 21.9 / -32 | 20.2 | 16.0 | 12/12 | 12/12 | -41 | 0.97 | – | – |
| flee_top10 | 23.1 / -30 | 21.8 / -33 | 19.5 | 14.5 | 12/12 | 10/12 | -40 | 0.93 | – | – |
| flee_calm | 23.0 / -24 | 20.4 / -39 | 19.2 | 13.7 | 12/12 | 10/12 | -39 | 0.94 | – | – |
| leaders_200d | 23.0 / -36 | 21.8 / -28 | 16.5 | 12.4 | 12/12 | 9/12 | -34 | 0.82 | – | – |
| flee_breadth_band10 | 22.2 / -24 | 17.7 / -32 | 15.9 | 11.2 | 12/12 | 7/12 | -37 | 0.85 | – | – |
| flee_trail25 | 21.8 / -30 | 21.0 / -27 | 19.0 | 13.6 | 12/12 | 11/12 | -35 | 0.95 | – | – |
| flee_world | 21.8 / -17 | 19.3 / -27 | 18.7 | 15.0 | 12/12 | 10/12 | -33 | 1.02 | – | – |
| flee_distance_band2 | 21.4 / -19 | 20.9 / -37 | 16.9 | 12.4 | 12/12 | 8/12 | -37 | 0.89 | – | – |
| flee_band6 | 21.2 / -32 | 24.9 / -35 | 17.4 | 12.8 | 12/12 | 9/12 | -36 | 0.81 | – | – |
| leaders_flee | 20.7 / -30 | 21.2 / -27 | 17.5 | 11.8 | 12/12 | 8/12 | -43 | 0.88 | – | – |
| flee_sp500 | 19.7 / -17 | 24.8 / -29 | 18.0 | 13.2 | 12/12 | 10/12 | -32 | 0.96 | – | – |
| trend_v2 | 19.6 / -34 | 20.6 / -28 | 16.9 | 12.8 | 12/12 | 8/12 | -33 | 0.89 | – | – |
| flee_world_band2 | 19.4 / -21 | 23.9 / -26 | 20.6 | 16.2 | 12/12 | 12/12 | -31 | 1.02 | – | – |
| flee_per_risk | 19.2 / -28 | 19.3 / -32 | 15.2 | 11.4 | 12/12 | 4/12 | -36 | 0.86 | – | – |
| flee_12_1 | 19.0 / -30 | 21.5 / -41 | 16.9 | 12.3 | 12/12 | 9/12 | -40 | 0.86 | – | – |
| leaders_blend | 19.0 / -55 | 23.7 / -35 | 16.7 | 11.7 | 12/12 | 9/12 | -54 | 0.77 | – | – |
| leaders_6m | 18.9 / -49 | 23.4 / -31 | 18.0 | 13.1 | 12/12 | 9/12 | -46 | 0.85 | – | – |
| flee_6m | 18.4 / -30 | 24.5 / -37 | 20.9 | 15.6 | 12/12 | 12/12 | -32 | 0.99 | – | – |
| breakout | 18.4 / -27 | 15.8 / -27 | 16.3 | 12.9 | 12/12 | 7/12 | -31 | 0.96 | – | – |
| leaders_world | 17.8 / -54 | 25.6 / -32 | 16.2 | 12.3 | 12/12 | 7/12 | -49 | 0.80 | – | – |
| flee_breadth | 17.6 / -22 | 15.4 / -30 | 15.7 | 11.4 | 12/12 | 5/12 | -38 | 0.89 | – | – |
| leaders_calm | 17.5 / -54 | 20.4 / -33 | 16.3 | 11.8 | 12/12 | 7/12 | -51 | 0.78 | – | – |
| flee_distance | 16.7 / -23 | 19.2 / -32 | 15.5 | 11.1 | 11/12 | 4/12 | -42 | 0.86 | – | – |
| leaders_breadth | 16.4 / -55 | 29.5 / -31 | 15.3 | 10.3 | 9/12 | 6/12 | -53 | 0.76 | – | – |
| leaders_stop15 | 16.0 / -49 | 28.5 / -36 | 15.9 | 11.8 | 12/12 | 7/12 | -46 | 0.81 | – | – |
| leaders_trail25 | 15.9 / -38 | 23.9 / -35 | 16.0 | 12.6 | 12/12 | 6/12 | -37 | 0.79 | – | – |
| leaders_200d_wide | 15.4 / -35 | 24.9 / -30 | 16.9 | 12.1 | 12/12 | 7/12 | -36 | 0.83 | – | – |
| leaders_3m | 15.2 / -41 | 17.3 / -42 | 15.4 | 11.3 | 12/12 | 6/12 | -39 | 0.78 | – | – |
| leaders_12m | 14.8 / -54 | 23.5 / -33 | 15.2 | 11.0 | 11/12 | 6/12 | -51 | 0.74 | – | – |
| leaders_per_risk | 14.7 / -54 | 21.1 / -30 | 14.2 | 10.5 | 11/12 | 2/12 | -50 | 0.72 | – | – |
| leaders_exit40 | 14.6 / -46 | 29.7 / -29 | 16.9 | 11.3 | 12/12 | 8/12 | -46 | 0.80 | – | – |
| leaders_no_filter | 14.4 / -62 | 22.7 / -36 | 13.6 | 12.1 | 12/12 | 4/12 | -63 | 0.70 | – | – |
| leaders_monthly | 14.2 / -54 | 30.7 / -31 | 16.9 | 12.9 | 12/12 | 9/12 | -48 | 0.80 | – | – |
| leaders_12_1 | 13.8 / -56 | 22.2 / -39 | 15.7 | 13.2 | 12/12 | 5/12 | -53 | 0.75 | – | – |
| leaders_top30 | 13.8 / -54 | 24.0 / -31 | 15.5 | 10.0 | 9/12 | 5/12 | -52 | 0.73 | – | – |
| leaders_top10 | 13.6 / -55 | 21.6 / -34 | 15.5 | 12.2 | 12/12 | 6/12 | -52 | 0.73 | – | – |
| pullback | 13.4 / -21 | 10.8 / -28 | 11.5 | 9.1 | 6/12 | 0/12 | -25 | 0.76 | – | – |
| control_random_hold | 12.3 / -52 | 17.9 / -37 | 17.5 | 12.8 | 12/12 | 9/12 | -51 | 0.83 | – | – |
| calm_risers | 11.6 / -44 | 9.1 / -32 | 10.3 | 9.4 | 2/12 | 0/12 | -45 | 0.73 | – | – |
| leaders_exit80 | 11.2 / -58 | 20.8 / -37 | 14.2 | 10.8 | 11/12 | 1/12 | -58 | 0.71 | – | – |
| flee_random | 9.8 / -24 | -0.4 / -29 | 7.0 | 4.7 | 0/12 | 0/12 | -30 | 0.57 | – | – |
| dip_20d | 8.3 / -25 | 8.0 / -33 | 5.2 | 1.7 | 0/12 | 0/12 | -37 | 0.40 | – | – |
| control_random_rotate | 7.2 / -39 | 4.3 / -32 | 6.4 | 3.5 | 0/12 | 0/12 | -40 | 0.48 | – | – |
| near_high | 7.0 / -45 | 11.0 / -34 | 10.8 | 8.6 | 5/12 | 0/12 | -42 | 0.67 | – | – |
| dip_target | 6.7 / -23 | 9.2 / -30 | 5.1 | 2.9 | 0/12 | 0/12 | -32 | 0.41 | – | – |
| *hold the index* | 15.8 / -50 | 16.1 / -38 | – | – | – | – | – | – | – | – |
| *hold the S&P 500* | 9.0 / -51 | 13.6 / -33 | – | – | – | – | – | – | – | – |
| *hold the MSCI World* | 3.2 / -68 | 11.0 / -34 | – | – | – | – | – | – | – | – |

- The versions that leave with the market fill the top of the table and stay ahead of the
  index in the check window, where they fell behind on each region alone. `flee_world`, the rule of
  `momentum-defensive`, has the best Sharpe ratio (1.02) with a median of 18.7 % a year and a
  median drawdown of -33 %.
- `leaders_12m`, the rule of `momentum-trend`, is in the lower half: 15.2 % a year, drawdown
  -51 %, behind eight random stocks held throughout (17.5 %).
- This table contains the first US sample, in which the market-exit rule did unusually well;
  the second US sample above does not repeat that. Read it as: on the mixed universe the agents
  trade, the market exit did not cost return and cut the drawdown. If one of the two templates
  is to be run on paper first, it should be `momentum-defensive`, for the drawdown and not for
  a higher return.

## Is choosing by replay worth anything?

`sc-lab walkforward` asks what all of the above assumes: that an algorithm with a good record
keeps it. Each year from 2010 it follows the candidate with the best return over the previous
three or five years (switching for free, which flatters it).

| universe | following the best of 3 years | of 5 years | candidates held throughout: best / median / worst | index |
|---|---:|---:|---:|---:|
| Europe | 22.2 % p.a., rank 3 of 48 | 20.3 %, rank 4 | 22.9 / 15.2 / 3.2 | 13.9 |
| US | 17.4 %, rank 34 | 25.3 %, rank 2 | 33.1 / 19.1 / 5.2 | 19.7 |
| both | 18.8 %, rank 32 | 16.6 %, rank 38 | 24.7 / 20.1 / 6.5 | 18.2 |

No. In Europe the follower ends near the top, in the US it depends on the lookback (and the
good result comes from following the random control through its lucky years), on both together
it ends below the median candidate. A record of three to five years does not tell which
algorithm will be ahead next. What does carry over is coarser: families, not members. Dip
buying is at the bottom in every universe and period, leader rotation in the upper half, and
the market exit lowers the drawdown everywhere. An automatic selector that switches the
agents to last year's winner would add trading and no return; it is not built.

## Trading costs beyond the order fee

Every replay above fills at the close and pays 0.99 EUR per order. `--slippage` adds a loss
on every fill, as half a spread plus the move between decision and fill would. Both universes
together, median of 12 samples, % a year:

| lost per fill | momentum-defensive rule | the same, monthly | momentum-trend rule | 8 random stocks held |
|---|---:|---:|---:|---:|
| 0 % | 18.7 | 21.0 | 15.2 | 17.5 |
| 0.2 % | 18.2 | 20.9 | 15.6 | 17.4 |
| 0.5 % | 16.7 | 20.1 | 15.0 | 17.4 |
| 1.0 % | 15.2 | 18.9 | 13.7 | 17.4 |

The defensive rule trades most (every market exit sells and later rebuys eight positions) and
loses about 0.35 points a year per 0.1 % of slippage; at 1 % per fill it is behind random
picks. Liquid index members during exchange hours trade at spreads well below 0.2 %, so the
ranking holds there. It would not hold for small caps or orders outside the main session. A
monthly run is cheaper to trade and came out ahead here, but on Europe alone it was the worst
of the market-exit versions, so the weekly schedule stays.

## Which of the leaders

The agent does not buy the strongest stock of the best fifth; it chooses among them by news and
judgement. The candidates `leaders_any_*` and `flee_world_any_*` buy from the best fifth in a
random order (four seeds each) and sell by rank as before. Median of 12 samples, % a year, and
the range of median drawdowns:

| | Europe | US, first sample | US, second sample |
|---|---:|---:|---:|
| plain rotation, strongest first | 16.8 | 14.8 | 13.0 |
| plain rotation, any leader (4 seeds) | 15.1 – 15.6 | 11.4 – 16.5 | 12.2 – 13.9 |
| with market exit, strongest first | 13.9 | 18.6 | 12.6 |
| with market exit, any leader (4 seeds) | 12.4 – 13.2 | 11.5 – 15.3 | 11.5 – 12.0 |
| drawdown with market exit, any leader | -21 to -26 | -27 to -30 | -25 to -27 |
| eight random stocks held | 11.8 | 27.1 | 13.7 |

- In Europe it costs about a point a year not to take the strongest, and any leader still
  beats random picks from the whole universe: belonging to the best fifth is what counts.
- In the first US sample "strongest first" with a market exit (18.6 %) is above all four
  random orders (11.5 to 15.3 %): part of that result was the luck of the order, which fits
  its failure to repeat on the second sample.
- The smaller drawdown of the market exit does not depend on the choice at all.

For the agent this means its choice among leaders can move the result by a few points a year
in either direction, and the replay cannot say in which. That is what the scorecard is for.

## Leaders that move together

The best fifth by 1-year return is often one theme: banks, defence, chip makers. `leaders_diverse_*`
and `flee_world_diverse_*` skip a candidate whose daily returns of the last six months correlate
above 0.4 or 0.6 with a position or with a stronger candidate of the same run. Median of 12
samples: % a year / median drawdown / Sharpe.

| | Europe | US, first sample | US, second sample |
|---|---:|---:|---:|
| plain rotation | 16.8 / -43 / 0.90 | 14.8 / -59 / 0.67 | 13.0 / -56 / 0.64 |
| ... correlation at most 0.6 | 16.8 / -41 / 0.95 | 15.0 / -58 / 0.69 | 13.3 / -56 / 0.65 |
| ... at most 0.4 | 18.2 / -35 / 1.00 | 15.4 / -50 / 0.71 | 15.8 / -56 / 0.75 |
| with market exit | 13.9 / -26 / 0.96 | 18.6 / -33 / 0.93 | 12.6 / -29 / 0.70 |
| ... correlation at most 0.6 | 13.5 / -24 / 0.99 | 17.6 / -35 / 0.91 | 12.6 / -28 / 0.72 |
| ... at most 0.4 | 11.9 / -19 / 1.02 | 18.3 / -36 / 0.99 | 13.9 / -29 / 0.82 |

At 0.4 the return per risk is higher in all six cases and the return in four; 0.6 changes
little. It is the only variation in this document that points the same way in every universe,
and it is a rule one would accept without a replay: eight positions that move as one are fewer
than eight. It was found by looking at all three universes; the synthetic worlds, which were not looked
at, agree (mean return of the momentum-trend rules +14.8 % against +9.9 %, drawdown -20 %
against -23 %). Both momentum playbooks ask for it, and the agent has `get_correlations` to
measure it.

**Checked afterwards on data nobody had looked at.** The remaining 202 S&P 500 members were
fetched only after the rule was shipped (`fetch --universe sp500 --exclude us us2 --name us3`),
with the expectation written down first: a higher return per risk for momentum, a smaller
drawdown for dividend.

| third US sample, median of 12 samples | % a year / drawdown / Sharpe | beat the index |
|---|---:|---:|
| plain rotation | 18.8 / -47 / 0.82 | 11/12 |
| ... correlation at most 0.4 | 18.3 / -43 / 0.85 | 6/12 |
| with market exit | 22.5 / -39 / 1.04 | 12/12 |
| ... correlation at most 0.4 | 20.1 / -38 / 1.02 | 11/12 |
| eight random stocks held | 13.2 / -53 / 0.69 | 0/12 |
| dividend rules 2005–2025, without / with the rule | +362 % / -43 → +731 % / -28 | |

For dividend the expectation holds, clearly. For momentum it does not: the drawdown is a little
smaller, the return a little lower, the return per risk the same within 0.03. The rule does
no harm there and no measurable good. It stays in the momentum playbooks as plain
diversification; the gain of the three earlier universes should be read as partly fitted.

The same sample is also a fourth reading on the main question: here both momentum rules are
well ahead of random picks (18.8 and 22.5 % a year against 13.2 %) and of the index of the
universe. Over four universes that makes Europe and one US sample clearly ahead, one US sample
ahead only with the market exit, and one not at all.

Smaller orders for volatile stocks were tried on top of this (`*_calm_25`, `*_calm_35`: the
order shrinks in proportion when a stock's 1-year volatility is above 25 or 35 %). It lowers
the return in all three universes and the return per risk in none or one of them: the money
not spent on a volatile leader sits idle. Not adopted.

A wider field of candidates was tried for the same reason, to keep the money working when the
best fifth holds no uncorrelated name (`entry_rank_pct` 30 or 40 instead of 20, with
`max_correlation` 0.4, through `--candidates-file`). The median return moves by at most a
point and a half in every universe, more often down than up. The best fifth stays.

## One random control is one lottery ticket

The control above is a single draw: eight stocks picked at random and held. `sc-lab monkeys`
draws it 100 times on each whole universe (2005-2025, no sampling) and counts how many draws a
rule beats. First line: the draws, median % a year (5th to 95th percentile) / median Sharpe.
Below: % a year / Sharpe (draws beaten by return, by Sharpe, of 100).

| rule | Europe | US 1 | US 2 | US 3 (holdout) |
|---|---:|---:|---:|---:|
| 100 random draws | 12.1 (10.2 to 14.6) / 0.66 | 14.5 (12.3 to 27.3) / 0.70 | 15.8 (12.7 to 19.8) / 0.73 | 14.4 (12.6 to 20.3) / 0.72 |
| strongest fifth, sold by rank | 15.2 / 0.86 (99, 99) | 16.1 / 0.70 (76, 46) | 10.7 / 0.55 (0, 0) | 20.7 / 0.88 (95, 100) |
| ... without correlated names (momentum-trend) | 20.4 / 1.07 (100, 100) | 19.3 / 0.82 (88, 88) | 16.4 / 0.72 (59, 36) | 18.2 / 0.85 (91, 99) |
| strongest fifth, out when the world market is weak | 14.3 / 0.99 (91, 100) | 20.4 / 0.95 (91, 100) | 14.7 / 0.77 (36, 76) | 25.6 / 1.11 (100, 100) |
| ... without correlated names (momentum-defensive) | 13.8 / 1.09 (84, 100) | 18.8 / 0.97 (87, 100) | 16.6 / 0.90 (62, 99) | 24.5 / 1.13 (100, 100) |
| random stocks, out when the world market is weak | 8.2 / 0.67 (0, 55) | 4.5 / 0.36 (0, 0) | 12.9 / 0.90 (11, 99) | 12.6 / 0.87 (6, 100) |
| the single control used everywhere else | 12.3 / 0.65 (58, 38) | 27.3 / 0.87 (96, 92) | 12.9 / 0.64 (11, 6) | 13.7 / 0.70 (25, 28) |
| buy the dip | 3.7 / 0.35 (0, 0) | 4.3 / 0.33 (0, 0) | 7.4 / 0.49 (0, 0) | 12.1 / 0.70 (2, 28) |

- The single control was a lucky draw in US 1 (better than 96 of 100) and an unlucky one in
  US 2 (better than 11). Comparisons against it elsewhere in this document are too hard on the
  rules in US 1 and too kind in US 2.
- The shipped playbooks do better against the whole distribution than against the one draw:
  momentum-trend is ahead of 88 to 100 draws in three universes and in the middle in US 2;
  momentum-defensive gives more return per risk than 99 or 100 draws in all four.
- Plain rotation without the correlation rule beats no draw at all in US 2. That universe
  remains the counterexample, and the correlation rule is what lifts the rule out of it.
- The market exit with random picks earns less than nearly every draw: the exit is worth
  taking for the drawdown, and only together with a reason to pick.
- One replay per rule on the whole universe: the rule's own number still hangs on a few names
  (compare the sampled medians in the short version).

### The same by decade

Draws beaten of 100, by return and by Sharpe, each decade replayed on its own:

| rule | Europe | US 1 | US 2 | US 3 (holdout) |
|---|---:|---:|---:|---:|
| **2005-2015** | | | | |
| strongest fifth, sold by rank | 89, 97 | 54, 31 | 2, 1 | 91, 90 |
| ... without correlated names (momentum-trend) | 90, 100 | 86, 87 | 8, 7 | 90, 89 |
| strongest fifth, out when the world market is weak | 100, 100 | 97, 100 | 67, 91 | 91, 100 |
| ... without correlated names (momentum-defensive) | 99, 100 | 97, 100 | 72, 99 | 94, 100 |
| **2016-2025** | | | | |
| strongest fifth, sold by rank | 78, 86 | 86, 87 | 15, 15 | 91, 50 |
| ... without correlated names (momentum-trend) | 83, 100 | 85, 71 | 61, 78 | 93, 66 |
| strongest fifth, out when the world market is weak | 1, 22 | 15, 3 | 0, 0 | 94, 50 |
| ... without correlated names (momentum-defensive) | 33, 86 | 2, 3 | 0, 0 | 87, 50 |

- momentum-trend is ahead of most draws in seven of the eight cells; the exception is US 2 in
  the first decade.
- The market exit carries the first decade (2008) and costs the second: in 2016-2025, a decade
  whose falls (2018, 2020, 2022) were short, it falls behind most random draws in
  three universes, by return per risk too. Over both decades together it is still ahead by
  return per risk everywhere, because one avoided 2008 outweighs ten years of small losses.
- So the choice between the two momentum templates is a view on whether a fall of the 2008
  kind comes during the holding period, not something the replay settles.

### Is there an exit that keeps 2008 and costs less afterwards?

Every exit rule in the lab, by decade, draws beaten of 100 by return and by Sharpe
(Europe · US 1 · US 2 · US 3):

| exit | 2005-2015 | 2016-2025 |
|---|---|---|
| world market below its 200-day average (momentum-defensive, without the correlation rule) | 100, 100 · 97, 100 · 67, 91 · 91, 100 | 1, 22 · 15, 3 · 0, 0 · 94, 50 |
| ... for two weekly reviews in a row | 99, 100 · 97, 100 · 67, 88 · 91, 100 | 6, 19 · 38, 8 · 0, 0 · 45, 9 |
| ... three | 98, 100 · 97, 100 · 79, 99 · 100, 100 | 2, 5 · 52, 13 · 0, 0 · 18, 2 |
| ... four | 89, 100 · 97, 100 · 77, 96 · 91, 100 | 65, 71 · 85, 66 · 7, 0 · 92, 36 |
| ... by 2 % or more | 99, 100 · 97, 100 · 67, 86 · 91, 100 | 57, 75 · 46, 10 · 0, 0 · 20, 5 |
| ... and a loss brake at -20 % | 100, 100 · 97, 100 · 45, 79 · 91, 100 | 1, 24 · 14, 3 · 0, 0 · 100, 90 |
| own index below its average by 3 % | 96, 100 · 97, 97 · 34, 39 · 90, 98 | 79, 99 · 50, 8 · 10, 0 · 100, 40 |
| ... by 6 % | 86, 99 · 97, 90 · 74, 76 · 88, 92 | 82, 100 · 6, 1 · 10, 0 · 67, 11 |
| fewer than half the stocks above their average | 76, 100 · 71, 93 · 7, 27 · 88, 99 | 67, 96 · 2, 1 · 0, 0 · 100, 95 |
| index far below its high | 44, 100 · 63, 92 · 29, 60 · 91, 100 | 20, 56 · 18, 8 · 0, 0 · 100, 96 |
| loss brake on the account, -20 % | 98, 100 · 89, 80 · 65, 72 · 88, 92 | 76, 79 · 46, 10 · 10, 3 · 87, 27 |
| loss brake on the account, -25 % | 99, 100 · 97, 97 · 63, 60 · 90, 98 | 76, 79 · 50, 15 · 0, 0 · 88, 27 |
| no exit, buy only in a calm market | 91, 99 · 97, 87 · 11, 11 · 91, 97 | 79, 93 · 65, 32 · 51, 41 · 93, 50 |

- No exit is ahead of most draws in all four universes in the second decade. By return per
  risk nearly every one holds in 2005-2015, US 2 being the weak spot there too.
- Waiting four weekly reviews looks like the answer (first decade kept, second decade ahead in
  three universes by return), but waiting two or three is worse than not waiting at all. A
  rule that only works at one setting is not a rule; not adopted, as before.
- US 2 defeats every exit in 2016-2025: 0 to 10 draws beaten by return, by all of them.
- Apart from that one setting, the loss brake costs least in the second decade among the
  rules that still protect in the first, and it is still behind the plain rotation of momentum-trend there.

The second decade had no fall that lasted. Any rule that sells into a fall is paid only when
the fall goes on, and nothing tried here can tell the two kinds apart in advance.

### The momentum family without a market exit, by decade

24 variants of the rotation and six combinations of the best three, each placed among the 100
draws in eight cells (four universes, two decades). Draws beaten by return, by Sharpe
(Europe · US 1 · US 2 · US 3); the last columns are the worst cell and in how many of the
eight the rule is ahead of more than half the draws.

| rule | 2005-2015 | 2016-2025 | worst | ahead in |
|---|---|---|---:|---:|
| 12-month return without the last month, best tenth | 83, 93 · 81, 56 · 55, 44 · 82, 76 | 88, 100 · 81, 58 · 57, 41 · 100, 71 | 55, 41 | 8, 6 |
| 12-month return without the last month | 85, 95 · 97, 91 · 41, 27 · 81, 75 | 86, 100 · 83, 66 · 88, 57 · 93, 49 | 41, 27 | 7, 6 |
| stop at -15 % | 98, 100 · 91, 80 · 56, 57 · 90, 89 | 82, 96 · 85, 74 · 32, 17 · 100, 66 | 32, 17 | 7, 7 |
| without correlated names (momentum-trend) | 90, 100 · 86, 87 · 8, 7 · 90, 89 | 83, 100 · 85, 71 · 61, 78 · 93, 66 | 8, 7 | 7, 7 |
| ... ranked without the last month | 91, 100 · 97, 97 · 74, 79 · 88, 87 | 83, 100 · 13, 3 · 65, 27 · 100, 96 | 13, 3 | 7, 6 |
| ... and a stop at -15 % | 99, 100 · 97, 97 · 39, 54 · 90, 90 | 83, 100 · 54, 32 · 10, 6 · 100, 99 | 10, 6 | 6, 6 |
| monthly runs | 42, 84 · 25, 27 · 82, 90 · 91, 98 | 96, 100 · 86, 79 · 55, 32 · 100, 99 | 25, 27 | 6, 6 |
| best tenth | 97, 99 · 97, 84 · 8, 7 · 86, 83 | 97, 100 · 83, 62 · 47, 36 · 100, 81 | 8, 7 | 6, 6 |
| plain rotation | 89, 97 · 54, 31 · 2, 1 · 91, 90 | 78, 86 · 86, 87 · 15, 15 · 91, 50 | 2, 1 | 6, 4 |
| near the high | 2, 22 · 5, 6 · 3, 11 · 0, 1 | 68, 86 · 48, 85 · 2, 16 · 5, 36 | 0, 1 | 1, 2 |
| pullback in an uptrend | 0, 6 · 91, 100 · 0, 1 · 15, 79 | 0, 22 · 1, 3 · 0, 0 · 0, 0 | 0, 0 | 1, 2 |
| calm risers | 45, 78 · 17, 63 · 6, 27 · 4, 36 | 0, 0 · 0, 2 · 0, 0 · 0, 4 | 0, 0 | 0, 2 |

- Rotating among the leaders is ahead of most random draws in six to eight of eight cells in
  nearly every form. The family works; the three rules at the bottom of the table do not.
- Every variant has one weak cell, and the weak cell moves: US 2 in the first decade for
  momentum-trend, US 1 in the second once the ranking leaves out the last month, US 2 in the
  second with a stop. Putting the best three together does not close the gap, it relocates it.
  That is what noise looks like.
- Leaving out the last month is the one change with support from elsewhere (it is the
  textbook form) and it has the mildest worst cell. The line at the top is the sixth pick from
  the same eight cells, the holdout included, and proves nothing by being first.
- momentum-trend stays as it is.

### A fifth universe, fetched afterwards

Everything above was read off the same four universes, the holdout included. So a fifth:
the members of the MSCI EMU that are in none of them, 138 eurozone stocks
(`sc-lab fetch --etf LU0846194776 --name eu2 --exclude real`). Nothing was changed after
looking at it. Draws beaten of 100, by return and by Sharpe:

| rule | 2005-2025 | 2005-2015 | 2016-2025 |
|---|---:|---:|---:|
| 100 random draws, % a year (5th to 95th) | 12.3 (9.1 to 16.3) | 11.8 (8.2 to 17.9) | 11.8 (8.4 to 16.8) |
| strongest fifth, sold by rank | 83, 98 | 90, 89 | 85, 96 |
| ... without correlated names (momentum-trend) | 99, 100 | 100, 100 | 99, 100 |
| ... ranked without the last month | 99, 100 | 89, 94 | 91, 99 |
| ... ranked without the last month, best tenth | 78, 94 | 75, 82 | 99, 100 |
| ... stop at -15 % | 100, 100 | 99, 98 | 85, 91 |
| ... monthly runs | 88, 91 | 75, 77 | 100, 100 |
| ... loss brake at -20 % | 94, 100 | 97, 99 | 43, 45 |
| out when the world market is weak | 77, 100 | 93, 100 | 0, 0 |
| ... without correlated names (momentum-defensive) | 75, 100 | 96, 100 | 0, 2 |
| ... after four weekly reviews | 72, 91 | 96, 100 | 17, 6 |
| buy the dip | 32, 86 | 61, 94 | 0, 0 |
| dividend playbook (with the correlation rule) | 13, 79 | | |
| ... before the correlation rule | 0, 0 | | |
| dividend, growing dividends only | 1, 3 | | |

- momentum-trend as shipped earns 17.8 % a year against 12.3 % for the median draw and is
  ahead of 99 or 100 draws in every window. None of the variants that looked better on the
  first four universes is better here; the pick from the top of that table (without the last
  month, best tenth) is the weakest of the rotations over the whole period.
- The market exit repeats its pattern exactly: ahead in the decade with 2008, behind every
  single random draw in 2016-2025 (6.9 % a year against 11.8 %). Waiting four reviews does not
  rescue it.
- The dividend playbook repeats too: less return than 87 of 100 draws, more return per risk
  than 79, and the correlation rule is what makes the difference.

### With the account as shipped

The comparisons above let budget and order limits grow with the account. `sc-lab monkeys
--account fixed` keeps both as shipped (2,000 EUR, 250 EUR an order), `--account reinvest`
lets the budget grow and keeps the order limits (the setting `reinvest_profits`). The draws
play under the same account. 2005-2025, % a year / Sharpe (draws beaten by return, by Sharpe,
of 100):

| | Europe | eurozone, fetched last | US 3 |
|---|---:|---:|---:|
| **fixed budget** | | | |
| 100 random draws | 9.3 (6.7 to 13.2) / 0.58 | 10.6 (6.2 to 15.4) / 0.61 | 12.6 (9.8 to 19.6) / 0.68 |
| momentum-trend | 10.5 / 0.95 (64, 100) | 8.3 / 1.00 (39, 100) | 10.5 / 0.77 (13, 83) |
| momentum-defensive | 6.7 / 1.08 (5, 100) | 7.4 / 1.15 (23, 100) | 10.2 / 1.06 (10, 100) |
| rotation without the correlation rule | 8.9 / 0.85 (37, 99) | 8.8 / 0.95 (41, 100) | 10.7 / 0.71 (14, 64) |
| dividend | 5.9 / 0.69 (3, 80) | 5.5 / 0.65 (2, 61) | 10.4 / 0.80 (11, 94) |
| **budget grows, order limits fixed** | | | |
| 100 random draws | 12.0 (10.3 to 14.6) / 0.65 | 12.1 (9.0 to 16.1) / 0.66 | 14.4 (12.6 to 20.2) / 0.73 |
| momentum-trend | 11.1 / 0.98 (20, 100) | 12.5 / 1.10 (52, 100) | 14.3 / 0.86 (48, 100) |
| momentum-defensive | 7.0 / 1.00 (0, 100) | 9.9 / 1.15 (22, 100) | 11.8 / 1.04 (0, 100) |
| rotation without the correlation rule | 12.6 / 0.87 (63, 99) | 13.8 / 0.93 (70, 100) | 16.6 / 0.82 (89, 96) |

- The return edge of momentum-trend is gone under both settings: somewhere between the 13th
  and the 64th draw of 100. A rule that sells needs to put the money back to work. With a
  fixed budget the gains it realises sit in cash for good; with a growing budget and 250 EUR
  an order (two orders a day, 1,500 EUR a week) it cannot reinvest fast enough once the account
  has grown. Eight random stocks that are never sold have neither problem: their winners
  simply keep growing.
- The return per risk stays ahead of nearly every draw, for the same reason turned around:
  part of the account is in cash.
- With `reinvest_profits` the correlation rule costs return (it turns down buys while money
  waits), the reverse of what it does on an account whose limits grow.
- So the edge measured in this document is the edge of the rule, and an account earns it only
  if the order limits grow with it. Whether they should is a question of how much one order
  may lose, not one the replay answers.

### What gives the account its edge back

The same comparison with one thing changed at a time (`sc-lab monkeys --limits`, `--buys`,
`--park`; the draws play under the same account). Draws beaten of 100, by return and by
Sharpe (Europe · eurozone fetched last · US 3):

| account | momentum-trend | rotation without the correlation rule | momentum-defensive |
|---|---|---|---|
| `reinvest_profits`, 250 EUR an order (as above) | 20, 100 · 52, 100 · 48, 100 | 63, 99 · 70, 100 · 89, 96 | 0, 100 · 22, 100 · 0, 100 |
| ... three buys a run | the same | the same | the same |
| ... 500 EUR an order (1,000 a day, 3,000 a week) | 87, 100 · 70, 100 · 91, 100 | 87, 99 · 87, 98 · 96, 100 | 9, 100 · 61, 100 · 62, 100 |
| ... 1,000 EUR an order (2,000 a day, 6,000 a week) | 95, 100 · 85, 97 · 99, 100 | 94, 100 · 85, 97 · 99, 100 | 83, 100 · 84, 100 · 93, 100 |
| fixed budget, idle cash in the MSCI World | 86, 46 · 51, 10 · 87, 81 | 62, 29 · 44, 2 · 60, 27 | 58, 0 · 48, 1 · 78, 2 |
| budget and limits grow with the account | 100, 100 · 99, 100 · 91, 99 | 99, 99 · 83, 98 · 95, 100 | 84, 100 · 75, 100 · 100, 100 |

- The size of an order is the bottleneck, not the number of buys: the momentum templates
  already buy twice a run and the executor allows two orders a day, so a third buy changes
  nothing. Doubling the order to 500 EUR brings momentum-trend back in front of 70 to 91
  draws, 1,000 EUR in front of 85 to 99.
- A fixed larger order is a blunt tool: with 1,000 EUR an order the first 2,000 EUR sit in
  two stocks, far from the 10 % a position the limits were meant to keep. What the growing
  account does (first line from the bottom) is keep an order at an eighth of the account
  whatever its size.
- Leaving the budget fixed and keeping the idle cash in a world ETF brings the return of
  momentum-trend to the middle or upper part of the draws and gives up the smooth ride: the
  cash was the cushion. For momentum-defensive it defeats the purpose.
- Not built: an option that lets the order limits follow the account (an order as a share of
  the strategy's account). It is the setting under which every result in this document was
  measured, and it raises what one order can lose as the account grows; that is for the owner
  to decide.

### A rule that suits the fixed budget: buy leaders and keep them

If realised gains cannot be put back to work, the rule should realise less. Variants that buy
by the same ranking and sell late or never, fixed budget as shipped, 2005-2025, draws beaten
of 100 by return and by Sharpe. Europe, the eurozone universe and US 3 were looked at first,
US 1 and US 2 afterwards as the check:

| rule | Europe | eurozone | US 3 | US 1 (check) | US 2 (check) |
|---|---:|---:|---:|---:|---:|
| momentum-trend | 64, 100 | 39, 100 | 13, 83 | 6, 65 | 15, 51 |
| sold only when out of the best 80 % | 32, 92 | 46, 100 | 32, 71 | 1, 9 | 1, 5 |
| ... 90 %, without correlated names | 68, 99 | 45, 100 | 55, 89 | 53, 73 | 31, 71 |
| never sold | 76, 82 | 99, 99 | 54, 21 | 91, 75 | 100, 100 |
| sold only 25 % below the purchase price | 74, 83 | 89, 94 | 91, 88 | 88, 70 | 100, 100 |

The last line by decade (fixed budget, 60 draws, beaten by return), next to momentum-trend:

| | Europe | eurozone | US 1 | US 2 | US 3 |
|---|---:|---:|---:|---:|---:|
| 2005-2015, held with a 25 % stop | 45 | 59 | 60 | 54 | 56 |
| 2005-2015, momentum-trend | 26 | 39 | 30 | 43 | 50 |
| 2016-2025, held with a 25 % stop | 58 | 43 | 58 | 25 | 22 |
| 2016-2025, momentum-trend | 50 | 43 | 2 | 12 | 50 |

- On the fixed budget, buying leaders and selling only on a 25 % loss earns more than most
  random draws in all five universes over twenty years, the two check universes included,
  and in eight of ten universe-decades. It is at least level with momentum-trend in nine of
  the ten.
- It is a different thing from the rotation: few trades, the budget is spent in the first
  weeks and afterwards only a stopped position is replaced, so much hangs on the day it starts
  (compare US 2 and US 3 between the decades). Its return per risk is that of a held basket,
  0.7 to 0.9 everywhere; the rotation with its cash reaches 0.95 and 1.0 in the two European
  universes and 0.7 to 0.8 in the US ones.
- Loosening the keep line of the rotation is not the same and does not work: selling at rank
  80 % is the worst line of the table.
- With `reinvest_profits` the picture is the same (held with a stop: ahead of 70 to 100 draws
  in the five universes).
- The 25 % is not a lone setting. Draws beaten by return with the stop at other levels
  (Europe · eurozone · US 1 · US 2 · US 3): 15 %: 77 · 95 · 89 · 100 · 90; 20 %: 74 · 88 ·
  89 · 100 · 91; 25 %: 74 · 89 · 88 · 100 · 91; 35 %: 77 · 89 · 89 · 100 · 91; 50 %: 87 ·
  98 · 89 · 100 · 63; no stop: 76 · 99 · 91 · 100 · 54. Anything from 15 to 35 % does the
  same; only in US 3 does it matter that there is a stop at all.
- What is bought matters less than that it is kept. The same rule choosing differently, draws
  beaten by return (Europe · eurozone · US 1 · US 2 · US 3): by 6-month return 81 · 90 · 100 ·
  100 · 76; by 12-month return without the last month 62 · 77 · 89 · 100 · 83; without
  correlated names 38 · 77 · 90 · 100 · 89; without the market filter 74 · 85 · 88 · 100 · 71;
  best tenth or best half instead of best fifth: no difference, the strongest are bought first
  either way. Buying the weakest instead: 88 · 4 · 67 · 64 · 100. Leaders are the steady
  choice (never below 74), laggards a coin that lands on either side; the correlation rule,
  which helps the rotation, does not help here.
- How much hangs on the start day: the same replay begun in other years and run to the end
  of 2025 (`sc-lab monkeys --account fixed --starts 2008 2011 2014 2017 2020`), fixed budget, draws beaten of 60 by return:

  | start | | Europe | eurozone | US 1 | US 2 | US 3 |
  |---|---|---:|---:|---:|---:|---:|
  | 2008 | held with a 25 % stop | 50 | 48 | 19 | 50 | 59 |
  | | momentum-trend | 46 | 31 | 0 | 4 | 4 |
  | 2011 | held with a 25 % stop | 56 | 59 | 39 | 40 | 36 |
  | | momentum-trend | 59 | 27 | 2 | 4 | 16 |
  | 2014 | held with a 25 % stop | 38 | 53 | 42 | 58 | 60 |
  | | momentum-trend | 50 | 37 | 3 | 22 | 47 |
  | 2017 | held with a 25 % stop | 60 | 28 | 54 | 57 | 23 |
  | | momentum-trend | 50 | 48 | 4 | 35 | 60 |
  | 2020 | held with a 25 % stop | 38 | 4 | 60 | 58 | 1 |
  | | momentum-trend | 55 | 39 | 49 | 39 | 59 |

  Begun in 2008, 2011 or 2014 the hold rule is ahead of more than half the draws in 14 of 15
  cells. Begun in 2017 or 2020 it is ahead in 6 of 10 and near the very bottom in two: over
  six or nine years eight stocks bought in the same weeks are one bet, and a bad start is not
  repaired, because nothing is replaced unless it falls 25 %. The rotation is steadier over
  those short stretches (ahead in 9 of 10) and worse over the long ones (6 of 15). The hold
  rule needs the years its playbook names as its horizon.
- Spreading the purchases does not cure that. One buy a month (the budget is spent after
  about eight months) or one a quarter (two years) instead of two a week, draws beaten of 60
  by return, weekly · monthly · quarterly:

  | start | Europe | eurozone | US 1 | US 2 | US 3 |
  |---|---:|---:|---:|---:|---:|
  | 2005 | 41 · 45 · 44 | 55 · 33 · 47 | 54 · 55 · 55 | 60 · 60 · 60 | 57 · 57 · 57 |
  | 2017 | 60 · 56 · 44 | 28 · 0 · 0 | 54 · 59 · 59 | 57 · 57 · 55 | 23 · 13 · 49 |
  | 2020 | 38 · 44 · 56 | 4 · 43 · 57 | 60 · 58 · 58 | 58 · 54 · 41 | 1 · 46 · 57 |

  Begun in 2020, weeks before the crash, buying slowly turns the two worst cells into
  ordinary ones. Begun in 2017 it makes the eurozone cell worse (0 of 60): a later purchase of the
  leaders of that universe did no better than an early one. Over
  the fifteen cells buying quarterly is better seven times and worse six. Not adopted.
- Neither does selling by rank only what has not gained (`rotate_losers`: the cost of a
  loser goes back into the fixed budget, a winner is kept). Over twenty years it equals the
  hold rule (64 · 88 · 88 · 100 · 95 of 100). By start year, draws beaten of 60 by return,
  held with a stop · losers rotated:

  | start | Europe | eurozone | US 1 | US 2 | US 3 |
  |---|---:|---:|---:|---:|---:|
  | 2008 | 50 · 50 | 48 · 57 | 19 · 20 | 50 · 19 | 59 · 59 |
  | 2011 | 56 · 55 | 59 · 60 | 39 · 39 | 40 · 16 | 36 · 52 |
  | 2014 | 38 · 47 | 53 · 24 | 42 · 2 | 58 · 55 | 60 · 50 |
  | 2017 | 60 · 60 | 28 · 56 | 54 · 55 | 57 · 57 | 23 · 13 |
  | 2020 | 38 · 58 | 4 · 57 | 60 · 60 | 58 · 60 | 1 · 50 |

  It repairs the start of 2020 completely and breaks three cells that were fine (US 2 from
  2008 and 2011, US 1 from 2014). Ahead of more than half the draws in 19 of 25 cells against
  20 of 25 for the hold rule: the weak cells move, they do not go away. Not adopted; with the
  correlation rule on top it swings more, not less.
- On the fairest data (the whole S&P 500 with join dates and departed members, see "Only
  from the day it joined the index"), fixed budget, % a year and baskets beaten of 30 by
  return:

  | start | median basket | held with a 25 % stop | the weakest, held the same way | rotation | S&P 500 |
  |---|---:|---:|---:|---:|---:|
  | 2005 | 10.3 | 20.5 (30) | 9.3 (6) | 7.8 (2) | 11.5 |
  | 2011 | 13.7 | 11.6 (6) | 14.2 (17) | 9.7 (0) | 15.0 |
  | 2016 | 13.9 | 41.5 (29) | 22.8 (29) | 14.5 (17) | 14.0 |

  The hold rule is first or last among the baskets, never in between, and from two of the
  three starts the weakest stocks held the same way do about as well: it behaves like one
  more basket with a wide spread, as a single purchase must. What the table does settle is
  the comparison it was made for: on a fixed budget it earns more than the rotation from all
  three starts, and the rotation is below nearly every basket.
- Shipped as the template `momentum-hold`, disabled like every template. It is for an
  account that keeps the fixed budget; with limits that follow the account the rotation is
  the better rule. The lab replays it as the candidate `leaders_hold_stop25`
  (`sc-lab monkeys --account fixed --only leaders_hold_stop25`), not as a strategy of its own.

### Which template on the fixed budget

All price-based templates on the account as shipped, begun in 2008, 2011, 2014, 2017 and 2020
and run to the end of 2025, in five universes: 25 replays each, each placed among 60 draws of
eight random stocks under the same account (`sc-lab monkeys --account fixed --starts ...`,
with `--slot dividend` for the dividend template). In how many of the 25 the template is
ahead of more than half the draws:

| template | by return | by return per risk | worst cells by return (of 60) |
|---|---:|---:|---|
| momentum-hold | 20 | 13 | 1, 4, 19 |
| momentum-trend | 15 | 18 | 0, 2, 3 |
| momentum-defensive | 2 | 15 | 0 in five cells |
| dividend | 3 | 14 | 1, 1, 2 |

- For return on a fixed budget only momentum-hold is ahead more often than not, and it pays
  for it in risk: ahead by return per risk in about half the cells, like the others.
- momentum-trend is the most even of the four: ahead in 15 by return and 18 by return per
  risk. Its weak cells are the US universes begun before 2017.
- momentum-defensive and dividend earn less than most random baskets nearly everywhere on
  this account. What they offer is a calmer account in roughly three cells of five, no more.
- The comparison is with random baskets from the same list of today's index members, which
  flatters the baskets and the templates alike. It says which rule to prefer, not what any of
  them will earn against an ETF.
- Against the yardsticks, the same replays with 2005 added (30 each), fixed budget, % a year:
  momentum-hold earned more than the S&P 500 in 23 of 30 and more than the MSCI World in 25,
  momentum-trend more than the S&P 500 in 9. Both figures owe much to the list of today's
  members. Against the equal-weight index of its own universe, which has the same advantage,
  momentum-hold is ahead in 16 of 30: a coin. Holding the leaders of a universe on a fixed
  budget earns about what the universe earns.

## Only from the day it joined the index

Every universe here is a list of today's index members. A rule replayed on it in 2005 may
buy a company that only joined the index in 2018, during the very rise that got it in. For
the S&P 500 the day each member joined is public (Wikipedia's list of constituents);
`sc-lab fetch --members --name <universe>` writes it into a fetched universe, and from then
on a rule, the random control included, sees a stock only from that day. Of the 147 stocks of
US 1, 59 were members before 2005, 40 joined in 2005-2015 and 48 since 2016.

2005-2025, % a year / Sharpe (draws beaten of 100 by return, by Sharpe). "before": the same
rule on the same universe without the dates, from the tables above.

| | US 1 | US 2 | US 3 |
|---|---:|---:|---:|
| **budget and limits grow with the account** | | | |
| 100 random draws | 13.3 (11.2 to 27.1) / 0.68 | 13.2 (10.8 to 19.7) / 0.66 | 11.9 (10.4 to 13.2) / 0.65 |
| momentum-trend | 9.2 / 0.53 (0, 0) | 10.5 / 0.60 (3, 12) | 13.7 / 0.73 (99, 93) |
| ... before | 19.3 / 0.82 (88, 88) | 16.4 / 0.72 (59, 36) | 18.2 / 0.85 (91, 99) |
| momentum-defensive | 8.1 / 0.58 (0, 6) | 9.6 / 0.69 (2, 59) | 10.9 / 0.76 (17, 99) |
| ... before | 18.8 / 0.97 (87, 100) | 16.6 / 0.90 (62, 99) | 24.5 / 1.13 (100, 100) |
| rotation without the correlation rule | 8.8 / 0.48 (0, 0) | 10.4 / 0.56 (3, 3) | 11.6 / 0.60 (39, 10) |
| ... ranked without the last month | 11.0 / 0.56 (4, 3) | 9.9 / 0.54 (2, 2) | 12.8 / 0.65 (82, 46) |
| S&P 500, held | 11.5 | 11.5 | 11.5 |
| **fixed budget** | | | |
| 100 random draws | 12.3 (9.4 to 26.9) / 0.67 | 11.7 (8.1 to 19.1) / 0.64 | 10.0 (7.7 to 11.9) / 0.61 |
| momentum-hold | 9.6 / 0.52 (6, 3) | 20.0 / 0.85 (100, 91) | 11.9 / 0.64 (95, 65) |
| momentum-trend | 6.7 / 0.53 (0, 5) | 7.1 / 0.61 (1, 34) | 8.0 / 0.69 (6, 85) |
| momentum-defensive | 5.6 / 0.57 (0, 8) | 5.8 / 0.67 (0, 63) | 6.1 / 0.69 (0, 85) |

- The rotation loses 5 to 10 points a year and its place among the draws in US 1 and US 2;
  the random baskets lose 1 to 3 points. The edge measured before was, for the larger part,
  the knowledge of who would be in the index.
- In US 3 momentum-trend still is ahead of 99 draws. One universe of three is what was left
  of "four of five".
- momentum-defensive keeps its return per risk in US 3 and partly in US 2 and loses it in
  US 1.
- momentum-hold on the fixed budget holds in two of three and falls to the bottom in US 1.
- This removes one of two flaws. The other: companies that left the index (taken over,
  shrunk, bankrupt) are not in the list at all. `sc-lab fetch --departed` adds those that left
  the S&P 500 since 2011 as far as their prices still exist: 98 of 307. They can be bought
  only while they were members. The whole dated S&P 500 (497 stocks) without and with them,
  2011-2025, budget and limits growing, % a year / Sharpe (draws beaten of 50):

  | | today's members | with the 98 that left |
  |---|---:|---:|
  | 50 random draws | 16.7 (13.8 to 29.8) / 0.89 | 15.2 (12.7 to 19.6) / 0.82 |
  | rotation without the correlation rule | 17.0 / 0.76 (30, 4) | 16.7 / 0.74 (36, 11) |
  | momentum-trend | 12.3 / 0.67 (0, 0) | 11.0 / 0.58 (0, 0) |
  | momentum-defensive | 13.1 / 0.80 (1, 7) | 11.9 / 0.75 (0, 12) |
  | buy leaders and keep them | 13.4 / 0.68 (1, 0) | 11.3 / 0.56 (0, 0) |
  | S&P 500, held | 15.0 | 15.0 |

  With the departed the median random basket earns what the S&P 500 earned (15.2 against
  15.0 % a year): for baskets this universe is close to a fair one. On it, from 2011, all
  three momentum templates earn less than every one of the 50 baskets and 3 to 4 points a
  year less than the index fund. Only the plain rotation keeps up with the baskets by return
  (36 of 50), with more risk than nearly all of them. The 209 companies whose prices are gone
  are still missing, and they are the takeovers and the bankruptcies.
- For the DAX the German Wikipedia lists the day of (the last) admission
  (`sc-lab fetch --members dax`); 17 of the 40 were members before 2005, 15 joined since 2016.
  2005-2025, % a year / Sharpe (draws beaten of 100), without · with the dates:

  | | without | with |
  |---|---:|---:|
  | 100 random draws | 11.2 / 0.63 | 9.1 / 0.53 |
  | rotation without the correlation rule | 14.4 / 0.85 (100, 100) | 12.1 / 0.74 (100, 100) |
  | ... ranked without the last month | 14.0 / 0.82 (100, 100) | 13.8 / 0.82 (100, 100) |
  | momentum-trend | 12.0 / 0.83 (71, 100) | 7.7 / 0.62 (2, 100) |
  | momentum-defensive | 10.8 / 0.96 (34, 100) | 8.1 / 0.88 (8, 100) |
  | dividend | 8.4 / 0.74 (0, 98) | 5.7 / 0.55 (0, 67) |
  | momentum-hold, fixed budget | 10.0 / 0.64 (71, 80) | 8.1 / 0.53 (86, 78) |
  | DAX members, equal weight, held | 12.5 | 12.5 |

  Here the rotation survives the dates: 3 points a year above the median basket and ahead of
  every draw, by return and by return per risk. The correlation rule is what fails: among the
  20 to 30 stocks that were members at a time it turns down too much, and momentum-trend as
  shipped falls behind the baskets. Forty stocks are a small universe; this is one result,
  and it points the other way from the US ones.
- The correlation rule on the four dated universes, % a year and share of the time invested,
  without the rule · with it at 0.4 · at 0.6: DAX 12.1 (87 %) · 7.7 (63 %) · 11.3 (83 %);
  US 1 8.8 (95 %) · 9.2 (84 %) · 6.7 (94 %); US 2 10.4 (95 %) · 10.5 (85 %) · 11.9 (95 %);
  US 3 11.6 (96 %) · 13.7 (87 %) · 12.3 (95 %). In the three larger universes the shipped
  0.4 is level or better. In the DAX it leaves more than a third of the account uninvested:
  among forty stocks too few pass. The templates ship with a universe of about 600, so the
  rule stays; a strategy narrowed to one small index should loosen it.
- The dated DAX in stretches that do not overlap (`sc-lab monkeys --data dax_m --stretches
  2005 2011 2017 2020 2023`), baskets beaten of 20 by return, rotation · ranked without the
  last month · with market exit: 2005-2010 17 · 19 · 20; 2011-2016 10 · 10 · 8; 2017-2019
  6 · 6 · 0; 2020-2022 1 · 0 · 0; 2023-2025 19 · 20 · 15. Ahead in the first and the last
  stretch, in the middle or behind in the three between. The twenty-year lead on the DAX is
  two stretches of five, as on the S&P 500 (there: 2005-2010 and since 2020).
- The CAC 40 the same way (`sc-lab fetch --etf LU0322250985 --name cac_m`, then `--members
  cac40`; the French Wikipedia has the day of first admission for 35 of the 40, and only six
  joined since 2005). 2005-2025 with the dates: the rotation 10.1 % a year against 9.6 % for
  the median basket, ahead of 38 of 60 by return and 43 by Sharpe; with market exit 8.2 %,
  ahead of 4 and 44. By stretch, baskets beaten of 20 by return, rotation · without the last
  month · with market exit: 2005-2010 19 · 19 · 20; 2011-2016 2 · 8 · 12; 2017-2019 18 · 18 ·
  0; 2020-2022 0 · 0 · 1; 2023-2025 5 · 3 · 1.
- Three markets by stretch, then: the rotation was ahead of most baskets in 2005-2010 in all
  three. After that the markets disagree: the S&P 500 since 2020, the DAX in 2023-2025, the
  CAC 40 in 2017-2019, and each was behind in stretches where another was ahead. Apart from
  the years around 2008 there is no stretch in which momentum worked everywhere.
- For the other European stocks (EURO STOXX 50, MSCI EMU) there are no such dates. Their
  results have the same flaw and could not be tested for it.
- Every momentum candidate of the lab on the three dated universes (109 rules, 60 draws,
  budget and limits growing): two are ahead of more than half the draws by return in all
  three, and two by return per risk. Two of 109 is what chance gives. Both are forms of
  buy-and-keep (leaders by 6-month return; leaders without correlated names), which is one
  purchase in 2005 and so one draw itself. No rotation, with or without market exit, is ahead
  in all three; the best of them by its worst universe beats 28 of 60.
- What does survive is on the risk side: momentum-defensive has a maximum drawdown of 26 to
  34 % where the median random basket has 44 to 51 %, and earns 8 to 11 % a year where the
  basket earns 12 to 13 %.
- The dated copies are `us_m`, `us2_m` and `us3_m`; the tables above this section were made
  without the dates and are kept as they were measured.

### Every momentum candidate on the fairest data

All 109 momentum candidates on the whole S&P 500 with join dates and departed members
(`spx_all`), begun in 2011 and in 2016, to the end of 2025, budget and limits growing, each
against 50 random baskets of the same start. The median basket: 15.2 % a year, Sharpe 0.82
from 2011; 14.8 %, 0.73 from 2016. The S&P 500 held: 15.0 and 14.0 %.

Nine candidates are ahead of more than half the baskets by return from both starts, one by
return per risk. % a year / Sharpe / maximum drawdown (baskets beaten of 50 by return, by
Sharpe):

| rule | from 2011 | from 2016 |
|---|---:|---:|
| rotation, sold by rank (momentum-trend since v5) | 16.7 / 0.74 / -36 (36, 11) | 21.8 / 0.87 / -35 (48, 45) |
| ... monthly runs | 18.0 / 0.78 / -35 (43, 16) | 21.8 / 0.85 / -36 (48, 42) |
| ... with a 25 % trailing stop | 17.4 / 0.78 / -31 (41, 16) | 18.5 / 0.79 / -45 (41, 32) |
| ... sold by rank only below a 100 % gain | 19.9 / 0.81 / -37 (48, 21) | 39.9 / 1.09 / -45 (49, 49) |
| leaders bought and never sold | 16.6 / 0.70 / -53 (34, 2) | 40.1 / 1.12 / -52 (49, 49) |
| the weakest bought and kept, 25 % stop | 18.5 / 0.84 / -41 (46, 30) | 22.9 / 0.84 / -43 (49, 40) |
| best tenth instead of best fifth | 14.6 / 0.68 / -34 (20, 1) | 21.2 / 0.86 / -36 (48, 43) |
| near the high | 12.2 / 0.74 / -26 (0, 11) | 11.5 / 0.73 / -30 (5, 24) |

- The rotation as shipped earns more than most random baskets and more than the index fund
  from both starts, 1.5 and 7 points a year above the median basket. From 2011 it takes more
  risk for it than nearly every basket (Sharpe 0.74 against 0.82); from 2016 it is ahead on
  both counts. That is what is left of the momentum edge on data that neither knows who will
  join the index nor forgets everyone who left: more return, not more return per risk.
- The 40 % a year of the rules that hold from 2016 is one purchase: a basket of the leaders
  of January 2016 that was never sold. The weakest stocks bought and kept do as well as the
  leaders from 2011. Buy-and-keep results are draws, as before.
- Nothing with a filter on top (the stock's own trend, its high, a calmer market, a narrower
  ranking) is better than the plain rotation from both starts.
- And the plain rotation stands alone among its neighbours from 2011: ranked by the 12-month
  return without the last month it earns 10.2 % a year, by 6 months 13.5, by a blend 13.2,
  with the keep line at 40 or 80 % 12.5 and 13.3, without the market filter 14.0, all below
  the median basket's 15.2. By the test applied to other rules in this document (a rule that
  works at one setting only is not a rule) its lead from 2011 is not established. From 2016
  the neighbours hold with it (17.8 to 22.7 against 14.8).

The rotation and four neighbouring settings from six starts, all run to the end of 2025
(`sc-lab monkeys --data spx_all --starts ...`), baskets beaten of 30 by return:

| start | rotation (momentum-trend) | without the last month | by 6 months | keep line at 80 % | without the market filter |
|---|---:|---:|---:|---:|---:|
| 2005 | 8 | 0 | 0 | 30 | 0 |
| 2008 | 1 | 0 | 4 | 1 | 0 |
| 2011 | 20 | 0 | 5 | 3 | 6 |
| 2014 | 22 | 15 | 4 | 18 | 14 |
| 2017 | 28 | 21 | 30 | 23 | 23 |
| 2020 | 30 | 30 | 30 | 30 | 30 |

- Every replay above ends in 2025, so the starts overlap and the last years count in all of
  them. The same in five stretches that do not overlap, each with baskets drawn afresh
  (`--stretches 2005 2011 2017 2020 2023`), baskets beaten of 30 by return, and the median basket's % a year:

  | stretch | median basket | rotation | without the last month | by 6 months | keep line at 80 % | with market exit |
  |---|---:|---:|---:|---:|---:|---:|
  | 2005-2010 | 5.1 | 24 | 0 | 2 | 28 | 30 |
  | 2011-2016 | 18.4 | 2 | 0 | 1 | 1 | 8 |
  | 2017-2019 | 10.3 | 1 | 0 | 23 | 1 | 0 |
  | 2020-2022 | 10.2 | 27 | 30 | 27 | 30 | 15 |
  | 2023-2025 | 9.3 | 29 | 28 | 30 | 30 | 29 |

  The rotation as shipped is ahead of most baskets in three stretches and behind nearly all
  of them in two, the nine calm years from 2011 to 2019. Every setting agrees only from 2020
  on (ahead) and in 2011-2016 (behind); in 2005-2010 and 2017-2019 the answer depends on the
  setting. The market exit was worth most in the stretch with 2008 and nothing in 2017-2019.
- What the momentum playbook tells the agent not to do was checked on this data too, % a
  year from 2011 · from 2016, against the rotation's 16.7 · 21.8: leaving out the strongest
  twentieth 12.2 · 11.2; a stop 15 % below the purchase price 12.7 · 16.4; selling below the
  200-day average 11.1 · 10.3; buying only leaders above their own average 12.9 · 20.5;
  buying without the market filter 14.0 · 18.8. Each costs from both starts, so those
  sentences of the playbook stand. A 25 % trailing stop is the one neighbour that does not
  cost from 2011 (17.4) and does from 2016 (18.5).
- The dividend playbook in the same five stretches (`--slot dividend`), baskets beaten of 30
  by return, by Sharpe: 13, 14 · 9, 25 · 7, 6 · 14, 17 · 22, 27. Below the median basket by
  return in four stretches of five, above it by return per risk in three: a basket of its
  own kind, somewhat calmer and somewhat poorer than a random one. Without the correlation
  rule and with growing dividends only it is no different (13, 15, 10, 11, 21 and 5, 16, 16,
  18, 19 by return).
- quality-value on this data, May 2024 to December 2025 (`--slot quality-value --phase
  reports_2024_25`), 50 baskets: 13.5 % a year, Sharpe 0.78, ahead of 36 baskets by return and
  37 by return per risk; the median basket earned 8.1 % and the S&P 500 15.0 %. Seven of the
  nine quality candidates are level with or ahead of the median basket. Better than a basket
  and behind the index, over twenty months in which a basket earned anything from -7 to
  +19 % a year: a first sign, no more.
- For the rotation, then, the lead over the whole period is the last six years. Before them the rule was ahead in
  one stretch of three, and only at some settings.
- Before 2011 the baskets still have a small advantage here (the companies that left before
  2011 are not in the data), which makes the early lines look a little worse than they were.
- The shipped setting is the best of the five, or level with the best, from three of the six
  starts and never the worst, which is as much as can be said for it.

## The correlation rule, taken out again

Playbook v4 told the momentum templates to skip a leader that had moved with a position
(correlation above 0.4). The evidence was the return per risk on four universes of today's
index members. On the cleanest data there is (the whole S&P 500 with the day each stock
joined and the companies that left, `spx_all`), budget and limits growing, to the end of 2025:

| start | | % a year | Sharpe | maximum drawdown |
|---|---|---:|---:|---:|
| 2005 | rotation | 11.7 | 0.54 | -51 |
| | ... without correlated names (0.4) | 9.7 | 0.49 | -51 |
| | ... (0.6) | 11.8 | 0.56 | -47 |
| 2011 | rotation | 16.7 | 0.74 | -36 |
| | ... without correlated names (0.4) | 11.0 | 0.58 | -33 |
| | ... (0.6) | 14.5 | 0.70 | -31 |
| 2016 | rotation | 21.8 | 0.87 | -35 |
| | ... without correlated names (0.4) | 15.0 | 0.74 | -42 |
| | ... (0.6) | 17.3 | 0.76 | -41 |
| 2005 | with market exit | 12.2 | 0.63 | -34 |
| | ... without correlated names (0.4) | 10.7 | 0.63 | -33 |
| 2011 | with market exit | 15.0 | 0.80 | -26 |
| | ... without correlated names (0.4) | 11.9 | 0.75 | -34 |
| 2016 | with market exit | 7.5 | 0.45 | -36 |
| | ... without correlated names (0.4) | 3.1 | 0.26 | -48 |

- The rule costs 1.5 to 7 points a year in all six comparisons and lowers the return per risk
  in five. The drawdown is 1 to 3 points smaller with it twice and 7 to 12 points larger three
  times. The account is as invested with it as
  without (94 against 97 %), so what it does is replace the leaders that run together, the
  ones that carry a trend, by weaker ones.
- On the dated DAX it also failed, there by leaving a third of the account uninvested.
- The gain it showed earlier came from universes in which every stock is a later index
  member; there the second-best choice was still a winner.
- So v5 takes the rule out of momentum-trend and momentum-defensive. `sc-lab run --variants
  v4` replays the playbooks with it.
- Dividend keeps the rule. With and without it on the same data: 9.8 and 9.7 % a year from
  2005, 14.6 and 13.1 from 2011, 6.2 and 7.1 from 2016. No case either way.
- This is the second time a rule adopted on the first universes did not hold on better data
  (the first was the market exit as the default of momentum-trend). Both times the better
  data was less flattering, not more.

## What the agent does on its own account

In the paper runs the agent did two things the playbook does not ask for: it left out leaders
whose own trend had broken (far below their high, under their 200-day average), and it was
wary of the name at the very top of the ranking (Moderna at +658 %). Both can be replayed.
Median of 12 samples, % a year / Sharpe:

| | Europe | US 1 | US 2 | US 3 |
|---|---:|---:|---:|---:|
| plain rotation | 16.7 / 0.91 | 14.6 / 0.65 | 12.7 / 0.64 | 18.8 / 0.82 |
| ... only leaders above their own 200-day average | 16.2 / 0.89 | 14.5 / 0.65 | 13.3 / 0.67 | 18.8 / 0.82 |
| ... and within 15 % of their high | 15.0 / 0.84 | 14.4 / 0.65 | 13.1 / 0.66 | 18.7 / 0.84 |
| ... without the best 5 % of the ranking | 14.8 / 0.83 | 10.1 / 0.54 | 11.7 / 0.60 | 13.8 / 0.68 |
| with market exit | 13.9 / 0.96 | 18.6 / 0.93 | 12.8 / 0.71 | 22.5 / 1.04 |
| ... without the best 5 % of the ranking | 12.7 / 0.91 | 9.7 / 0.62 | 10.2 / 0.66 | 15.2 / 0.85 |
| in the market from November to April only | 12.1 / 0.86 | 8.6 / 0.51 | 6.7 / 0.42 | 11.7 / 0.63 |

- Insisting on an intact trend changes nothing either way: a leader by 1-year return is nearly
  always above its average anyway. The agent may keep the habit.
- Leaving out the very top costs 1 to 9 points a year in every universe, with and without the
  market exit. The names that look too far gone are where much of the return of this rule
  comes from. Both momentum playbooks now say that a large rise is not by itself a reason to
  pass.
- The calendar ("sell in May") is the worst rule tried apart from dip buying.

## Reinvesting profits

A strategy's budget is a cap on what is invested at cost. By default it never moves: gains are
not reinvested, and losses do not shrink it. The strategy setting `reinvest_profits` (off by
default) adds realised gains to the cap and subtracts realised losses; the order limits stay
as they are. `--variants v4r` replays that, `v4c` also scales the order limits with the
account. 2005–2025, return % / maximum drawdown %:

| universe | budget | momentum-trend | momentum-defensive | dividend | index | S&P 500 |
|---|---|---:|---:|---:|---:|---:|
| Europe | fixed (v4) | +728 / -29 | +290 / -14 | +241 / -40 | +1264 / -57 | +877 / -51 |
| Europe | reinvested (v4r) | +822 / -31 | +319 / -13 | +359 / -38 | | |
| Europe | limits grow too (v4c) | +4250 / -34 | +1479 / -22 | +556 / -44 | | |
| Europe + US | fixed (v4) | +609 / -35 | +484 / -12 | +527 / -46 | +2334 / -50 | +877 / -51 |
| Europe + US | reinvested (v4r) | +1269 / -43 | +816 / -12 | +920 / -54 | | |
| Europe + US | limits grow too (v4c) | +3863 / -52 | +5843 / -43 | +1349 / -56 | | |

Reinvesting alone adds a tenth in Europe and doubles the result on the larger universe. It
does not get all the way, because 250 EUR orders at two a week cannot keep a grown account
invested, least of all when candidates that move with a position are skipped: the money waits
for an uncorrelated leader. An owner who turns `reinvest_profits` on should
raise `max_order_eur` from time to time. The drawdown grows with the share invested. (The
replay also reinvests dividends and deducts fees; the executor's cap counts price gains and
losses of closed trades only.)

## A market exit that waits

The flash crash suggests waiting before leaving: sell only when the world market has been
below its 200-day average in two, three or four weekly reviews in a row
(`flee_world_after2` … `after4`). Median of 12 samples, % a year / drawdown / Sharpe:

| leave after | Europe | US 1 | US 2 | US 3 | synthetic worlds, mean return |
|---|---:|---:|---:|---:|---:|
| the first weak review (shipped) | 13.9 / -26 / 0.96 | 18.6 / -33 / 0.93 | 12.8 / -29 / 0.71 | 22.5 / -39 / 1.04 | +4.9 % |
| two in a row | 13.3 / -35 / 0.89 | 19.1 / -32 / 0.92 | 13.0 / -34 / 0.69 | 21.4 / -35 / 1.01 | +6.2 % |
| three | 12.5 / -40 / 0.83 | 18.7 / -39 / 0.86 | 12.8 / -48 / 0.63 | 17.9 / -40 / 0.85 | +8.3 % |
| four | 13.3 / -36 / 0.84 | 19.3 / -38 / 0.88 | 12.8 / -48 / 0.64 | 18.5 / -41 / 0.89 | +8.2 % |

Waiting helps in the synthetic flash crash (+16 % instead of +3 % with four reviews) and hurts
on the real universes: the return does not improve (it falls in the third US sample) and the
drawdown the rule exists to limit comes back in three of four. The real bear markets of 2008 and 2022 did not start with a dip that reversed. The
exit stays immediate.

## A loss brake on the strategy's own account

Another way to limit the damage that needs no market signal: when the strategy's account is
15, 20 or 25 % below its high, sell everything, buy nothing for eight runs and count the high
afresh (`leaders_brake*`, `flee_world_brake20`). Median of 12 samples, % a year / drawdown /
Sharpe:

| | Europe | US 1 | US 2 | US 3 |
|---|---:|---:|---:|---:|
| plain rotation | 16.7 / -43 / 0.91 | 14.6 / -59 / 0.65 | 12.7 / -55 / 0.64 | 18.8 / -47 / 0.82 |
| ... with a brake at 20 % | 15.5 / -32 / 0.91 | 14.5 / -46 / 0.68 | 12.5 / -48 / 0.65 | 17.9 / -41 / 0.82 |
| ... at 15 % | 14.6 / -31 / 0.90 | 15.8 / -44 / 0.73 | 12.4 / -45 / 0.63 | 18.4 / -41 / 0.88 |
| with market exit | 13.9 / -26 / 0.96 | 18.6 / -33 / 0.93 | 12.8 / -29 / 0.71 | 22.5 / -39 / 1.04 |
| ... and a brake at 20 % | 13.9 / -25 / 0.97 | 18.8 / -31 / 0.93 | 12.3 / -31 / 0.68 | 23.4 / -29 / 1.09 |

The brake takes 6 to 13 points off the drawdown of plain rotation for about a point of return
a year, in every universe: a real but smaller protection than the market exit, which reacts
before the account has lost a fifth. On top of the market exit it adds little. It would
belong in the executor, which knows the account, not in a playbook; it is not built, because
the market exit does the same job better and already exists as momentum-defensive.

## Shares too expensive for one order

Only whole shares can be ordered. With the shipped limit of 250 EUR per order, 22 % of the
European universe and 22 to 30 % of the US samples cannot be bought at today's prices (Allianz,
Munich Re, ASML, most large US technology names); at 500 EUR it would be 5 to 8 %.
`screen_universe` lists them for the agent. Does it cost return? The same rules with orders of
500 and 1,000 EUR and budgets of 4,000 and 8,000 EUR, so that there are still eight positions
(variant keys `budget` and `limits`), 2005–2025, return %:

| | Europe | US, first sample | US, second sample |
|---|---:|---:|---:|
| momentum-trend, 250 / 500 / 1,000 EUR | +728 / +792 / +804 | +609 / +623 / +483 | +505 / +716 / +872 |
| momentum-defensive | +290 / +315 / +344 | +459 / +484 / +510 | +404 / +388 / +417 |
| dividend | +241 / +236 / +237 | +515 / +527 / +579 | +547 / +549 / +550 |

Larger orders are a little better more often than not, most steadily for momentum-defensive.
For momentum-trend the picture is mixed (one US sample falls from +609 to +483 % at 1,000 EUR). The limit of 250 EUR is a safety choice of the owner; this says that
raising it together with the budget would not hurt the rules, not that it must be raised.

## How often to run

The defensive rule with other rhythms, median of 12 samples, % a year / median drawdown:

| | Europe | US | both |
|---|---:|---:|---:|
| weekly (shipped) | 13.9 / -26 | 18.6 / -33 | 18.7 / -33 |
| twice a week | 14.0 / -24 | 17.9 / -37 | 18.4 / -28 |
| daily | 11.7 / -27 | 15.4 / -30 | 16.2 / -31 |
| buy daily, review positions weekly | 14.2 / -25 | 17.6 / -32 | |
| monthly | 11.8 / -33 | 18.0 / -36 | 21.0 / -37 |

Daily runs churn. Buying daily while selling weekly gets back into the market sooner after an
exit and is slightly better in Europe and slightly worse in the US. Nothing beats the weekly
run in more than one universe; it stays.

## How many positions

The shipped limits (250 EUR per order on a 2,000 EUR budget) make eight positions.
`--positions` sizes orders for another number. Both universes together, median of 12 samples,
% a year / median drawdown:

| positions | momentum-defensive rule | momentum-trend rule | random stocks held |
|---:|---:|---:|---:|
| 4 | 22.1 / -43 | 18.7 / -57 | 13.2 / -56 |
| 8 | 18.7 / -33 | 15.2 / -51 | 17.5 / -51 |
| 16 | 14.2 / -24 | 14.6 / -44 | 15.4 / -53 |
| 32 | 9.9 / -18 | 13.9 / -41 | 14.8 / -49 |

Fewer positions mean more return and more drawdown for both rules: the strongest names carry
the result. The defensive rule suffers most from many positions, for a mechanical reason: with
two buys a week it needs four weeks to be invested again after a market exit with eight
positions, and four months with 32. Eight is a sensible middle and stays.

## On real annual reports

Yahoo serves about four fiscal years of annual reports per company. Each report counts from 90
days after its balance sheet date, and the first one only as the year to compare with, which
leaves one stretch where the rules of `quality-value` and the cash-flow cover of `dividend` see
real figures: May 2024 to December 2025 (`--phases reports_2024_25`). Return % / maximum
drawdown %, fixed budget:

| universe | index | quality-value | dividend | dividend before the correlation rule |
|---|---:|---:|---:|---:|
| Europe (59 of 72 with reports) | +41 / -15 | +17 / -6 | +71 / -16 | +79 / -18 |
| US, first sample (130 of 147) | +19 / -22 | +29 / -28 | +19 / -16 | +17 / -18 |
| US, second sample (134 of 148) | +15 / -22 | +9 / -9 | +3 / -16 | +15 / -20 |

- **quality-value** bought 8 to 12 times in 20 months and was 55 to 70 % invested. Against the
  index at the same exposure it is behind in Europe (edge -5 points), ahead in one US sample
  (+16) and level in the other (+1). That is one market phase and a few dozen trades: it says
  the rules produce a sane, small portfolio (Deutsche Börse, Scout24, Inditex, ASML at the
  start in Europe), not that they work. Banks and insurers are left out: they report no
  operating income, and their margins and cash flows do not compare.
- **dividend** in Europe is one bet, not a result. Its first candidates in May 2024 were Intesa
  Sanpaolo, ING, AXA, BBVA, Allianz and UniCredit. Banks and insurers are checked by dividends
  against earnings (at most 60 %) instead of free cash flow, which means little for them, and
  they pass honestly: high yields, low payouts. European banks then had their best run in
  decades. A rule that ranks by covered yield buys one industry at a time.
- That is what the correlation rule of the momentum playbooks is for, and it was tried here:
  skip a candidate that correlates above 0.4 with a position. Over 2005–2025 it cut the maximum
  drawdown of the dividend rules in every data set (Europe -53 to -40 %, first US sample -54
  to -41 %, second -50 to -49 %, synthetic worlds -17 to -15 %) and raised the return in the two
  US samples (+385 to +515 %, +476 to +547 %) while Europe stayed level (+244 to +241 %). In
  the 20 months above it cost return in two of three universes. The dividend playbook asks for
  it now; the evidence is the smaller drawdown, not the return.

Nine variations of the quality-value rules on the same 20 months, all four universes
(`sc-lab scoreboard --slot quality-value --phase reports_2024_25 --data real us us2 us3`), median
of 12 samples: % a year / drawdown / Sharpe.

| quality-value rules | Europe | US 1 | US 2 | US 3 |
|---|---:|---:|---:|---:|
| shipped | 6.9 / -6 / 0.98 | 12.6 / -22 / 0.82 | 4.3 / -9 / 0.50 | 11.7 / -15 / 0.92 |
| without the valuation test | 6.3 / -13 / 0.59 | 16.3 / -27 / 0.75 | 12.4 / -22 / 0.70 | 4.1 / -19 / 0.35 |
| only what is cheap | 0.6 / -4 / 0.21 | 10.2 / -13 / 0.97 | 4.6 / -7 / 0.64 | 6.3 / -5 / 1.02 |
| debt at most two years of cash flow | 4.2 / -5 / 0.97 | 14.6 / -20 / 0.94 | 3.8 / -6 / 0.54 | 12.0 / -8 / 1.37 |
| only above the 200-day average | 7.0 / -6 / 1.00 | 15.1 / -21 / 0.99 | 2.8 / -7 / 0.44 | 11.6 / -11 / 1.28 |
| without correlated names | 5.7 / -6 / 0.94 | 9.3 / -19 / 0.69 | 2.8 / -7 / 0.47 | 8.1 / -12 / 0.91 |

Dropping the valuation test deepens the drawdown in all four universes (it doubles in two) and
lowers the return per risk in three, which is some support for the "reasonable price" half of the playbook;
in the synthetic worlds, where quality pays by construction, the same change raises the return.
Stricter debt and a trend filter are a little better in three of four. The correlation rule does
not help a strategy that holds few positions. None of this is more than a hint: twenty months,
a strategy that is half in cash, and returns far below the index in Europe (about 23 % a year).
The playbook is unchanged.

The same annual reports are what the agent now gets for European companies, which have no SEC
filings (see `get_security_dossier`). In a paper run of the dividend strategy on the DAX 40
(2026-11-24, 0.64 USD) the agent rated five companies from them: Deutsche Post 4 (dividend 34 %
of free cash flow, net debt 3.7 years of it), Deutsche Telekom and Henkel 3, Deutsche Bank 3
judged by dividends against earnings, E.ON 2 because free cash flow was negative in three years
while it paid dividends. It proposed one buy, left out four names whose share costs more than
the order limit, and said which figures were missing. A run of quality-value the same day
(0.60 USD) rated four companies and proposed nothing, because its playbook still demanded SEC
fundamentals by name and the agent took the annual reports for a lesser substitute; it also
shortlisted only companies that file with the SEC. The playbook now accepts both sources, asks
for lower confidence on annual reports alone and leaves out banks and insurers, as the replay
does. Run again with that wording (0.73 USD), the agent used the annual reports, kept every
confidence at 0.6 or below, left the banks out and proposed one buy, Scout24: revenue +14.7 %,
operating margin 45 %, almost no net debt, P/E about 24. It is one of the names the replay's
rules started with.

### quality-value among 100 random draws

`sc-lab monkeys --slot quality-value --phase reports_2024_25`, May 2024 to December 2025, the
only stretch with real annual reports. % a year / Sharpe (draws beaten by return, by Sharpe,
of 100):

| rule | Europe | US 1 | US 2 | US 3 (holdout) |
|---|---:|---:|---:|---:|
| 100 random draws | 22.7 (9.6 to 47.7) / 1.40 | 9.3 (-1.0 to 25.8) / 0.55 | 7.7 (-4.1 to 18.8) / 0.47 | 16.9 (-0.2 to 62.8) / 0.91 |
| shipped playbook | 9.9 / 1.11 (8, 23) | 15.3 / 0.82 (76, 77) | 5.5 / 0.54 (38, 58) | 15.8 / 0.99 (48, 55) |
| at any price | 10.6 / 0.80 (8, 7) | 21.6 / 0.86 (89, 79) | 15.1 / 0.80 (85, 86) | 5.8 / 0.47 (20, 21) |
| low debt | 6.2 / 1.02 (1, 17) | 17.8 / 0.93 (82, 83) | 5.1 / 0.61 (33, 70) | 16.9 / 1.59 (50, 92) |
| cheap only | 0.6 / 0.21 (0, 0) | 15.7 / 1.10 (77, 92) | 5.5 / 0.64 (38, 73) | 9.9 / 1.22 (31, 68) |

The playbook sits in the middle of the draws in two universes, in the upper quarter in one and
near the bottom in Europe, where it may not buy the banks that carried those twenty months.
Over so short a stretch eight random stocks earn anything between -4 % and +63 % a year, so
this says only that there is no sign of an edge yet, not that there is none. No candidate is
ahead of the shipped one in all four.

## Dividend tournament

Run before the correlation rule was added to the dividend rules, on payment history alone.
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

Later, over all four universes (`sc-lab scoreboard --slot dividend --data real us us2 us3`),
median % a year / drawdown / Sharpe; no variant beat the index of its universe in more than 3
of 48 samples:

| dividend rules | Europe | US 1 | US 2 | US 3 |
|---|---:|---:|---:|---:|
| before the correlation rule | 9.2 / -55 / 0.58 | 11.7 / -53 / 0.64 | 10.6 / -52 / 0.59 | 10.9 / -47 / 0.61 |
| with it (shipped) | 8.7 / -37 / 0.70 | 11.0 / -45 / 0.67 | 11.3 / -46 / 0.66 | 11.7 / -41 / 0.71 |
| growing dividends only | 10.8 / -50 / 0.66 | 14.4 / -52 / 0.71 | 11.8 / -49 / 0.63 | 11.4 / -50 / 0.64 |
| growing dividends, with the rule | 9.2 / -42 / 0.72 | 13.8 / -40 / 0.74 | 10.6 / -44 / 0.61 | 12.7 / -38 / 0.70 |
| with a market exit | 7.7 / -22 / 0.71 | 7.1 / -24 / 0.62 | 7.5 / -22 / 0.66 | 5.8 / -26 / 0.54 |
| eight random stocks held (from the momentum table) | 11.8 / -66 / 0.65 | 27.1 / -60 / 0.88 | 13.7 / -51 / 0.68 | 13.2 / -53 / 0.69 |

The correlation rule raises the return per risk of the dividend rules in all four universes
and lowers the drawdown by 6 to 18 points. With it the strategy earns about what random picks
earn, with a smaller drawdown: an income strategy that does not beat the market, which is
what one would expect of it. A market exit costs it a third to a half of the return.

## Dividend rules among 100 random draws

`sc-lab monkeys --slot dividend`: every dividend candidate against the same 100 draws of eight
random stocks, held (see "One random control is one lottery ticket"). 2005-2025, whole
universes. % a year / Sharpe (draws beaten by return, by Sharpe, of 100); the best and the
shipped ones:

| rule | Europe | US 1 | US 2 | US 3 (holdout) |
|---|---:|---:|---:|---:|
| 100 random draws | 12.1 (10.2 to 14.6) / 0.66 | 14.5 (12.3 to 27.3) / 0.70 | 15.8 (12.7 to 19.8) / 0.73 | 14.4 (12.6 to 20.3) / 0.72 |
| shipped playbook (with the correlation rule) | 9.2 / 0.70 (0, 72) | 12.5 / 0.73 (7, 66) | 12.5 / 0.68 (5, 16) | 13.1 / 0.83 (15, 97) |
| ... before the correlation rule | 9.9 / 0.60 (4, 11) | 11.2 / 0.60 (0, 2) | 10.0 / 0.55 (0, 0) | 12.7 / 0.71 (8, 31) |
| growing dividends only | 11.4 / 0.67 (31, 55) | 15.6 / 0.74 (69, 69) | 9.8 / 0.54 (0, 0) | 11.9 / 0.66 (1, 10) |
| growing dividends, correlation rule | 10.5 / 0.75 (7, 86) | 12.7 / 0.71 (7, 54) | 11.0 / 0.62 (0, 3) | 14.0 / 0.76 (33, 67) |
| with market exit | 9.2 / 0.80 (0, 97) | 6.9 / 0.60 (0, 2) | 7.5 / 0.65 (0, 8) | 6.3 / 0.58 (0, 2) |

- By return the dividend playbook is below nearly every draw of random stocks in all four
  universes: 0 to 15 of 100 beaten. None of the 17 candidates changes that anywhere except
  "growing dividends only" in US 1. Picking by covered yield costs return against not picking
  at all, on today's index members over these twenty years.
- What it buys is a smoother ride, and only with the correlation rule: more return per risk
  than 66 to 97 draws in three universes (16 in US 2), and a smaller maximum drawdown than 100,
  70, 26 and 99 of the draws. It is also less invested (77 to 94 % against 99 %).
- A market exit does not suit this strategy outside Europe.
- This is harder on the playbook than the comparison with the single control further up, which
  happened to be an average draw in Europe and a poor one in US 2 and US 3.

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
- **Long bear markets** (2000–03, 2007–09): the market filter stops new buys, but
  momentum-trend holds what it has and falls with the market (-39 % in 2007–09).
  momentum-defensive is out of the market (-5 %). Dividend falls too: the cut that triggers the
  sale comes after the fall.
- **Fast crash and rebound** (2020): a good phase for momentum-trend (+22 %), because it does not
  sell at the low. momentum-defensive sells and buys back higher (+3 %); dividend (-26 %) and
  news-event (-24 %) sell on weakness.
- **Sideways and rotation** (2015–16, synthetic rotation): momentum earns nothing; quality and
  dividend are indifferent to it.
- **Rate shock** (2022): momentum's worst phase against the index (-12 % for both against
  -5 %): last year's winners were what got sold. Dividend names held up (+4 %).
- **Narrow trends** (2017): momentum-trend is far ahead of every benchmark (+43 % against +19 %).
- **Five more synthetic phases**, added last and not used for anything else:
  - *Flash crash* (three days of panic, recovered in weeks): the worst case for a market
    exit. momentum-defensive sells into the low and ends at +2 % against +39 % for the index;
    momentum-trend holds on and makes +20 %.
  - *Stagflation* (two years of a slowly falling market): momentum-trend finds the few sectors
    that rise (+14 % against -3 %); momentum-defensive is out of step with a market that keeps
    crossing its average (-16 %); dividend does best (+19 %).
  - *Melt-up*: everything rises and every strategy lags the index, quality-value least.
  - *Sector collapse under a flat index*: the momentum rules earn nothing (+5 % and -1 %), the
    two strategies that read balance sheets do well.
  - *L-shaped fall*: nobody is protected by rules that react to prices after the fact; the
    momentum rules lose about as much as the index (-17 % and -15 % against -18 %), with a
    smaller drawdown on the way.

## Conclusions by strategy

- **momentum-trend** and **momentum-defensive**: the only strategies that kept up with the
  benchmarks in these replays, and only with reinvested profits. Their return over random
  picks from the same universe did not repeat on a second US sample; the smaller drawdown of
  the defensive one did. Expect drawdowns of 30–50 % from the first and
  25–35 % from the second, which trades more and lags in markets that recover quickly.
- **quality-value**: best risk-adjusted result in the synthetic worlds, by construction. On
  real annual reports it could be replayed for 20 months only, with mixed results. It still
  stands on the least evidence.
- **dividend**: low turnover, behaves like the market with a value tilt, and lags all three
  benchmarks over 20 years. It also earns less than nearly every draw of eight random stocks
  from its own universe; what it offers is less drawdown, not more return. Good in 2011–12 and 2022, bad when dividends are cut across the
  board (2008, 2020).
- **news-event**: not shown to work. The synthetic result assumes the effect; the real proxy
  loses money. Keep it on paper until a real news history (the journal of live paper runs) says
  otherwise.

What the lab cannot tell: whether the model picks better than the rules. The journal records
the price at every rating, so paper trading over months is the test for that. `sc-research journal scorecard`
reads it off: per strategy the gain against the same euros in an MSCI World ETF on the same days,
and per score what the rated securities did since.
