"""Price-based algorithms that compete in `sc-lab tournament`.

Each is a parameter set for the momentum-trend rules (`policy.py`). They cover different ideas
of what to buy (leaders, steady risers, pullbacks, breakouts, calm stocks) and when to leave
(rank, trend, time, market). Two controls pick at random: what they earn is what the universe
and eight concentrated positions give without any skill.
"""

from __future__ import annotations

from typing import Any

SLOTS = ("momentum-trend", "dividend", "quality-value")  # strategies whose rules the tournament can vary

# Rank rotation of playbook v3, with an empty screen; nothing here inherits what a later playbook added. `flee_world` plus a small screen is the momentum-defensive template.
ROTATE: dict[str, Any] = {
    "criteria": {},
    "rank": "return_pct",
    "entry_rank_pct": 20,
    "exit_rank_pct": 60,
    "regime": "trend",
    "market_exit": False,
    "max_correlation": None,
    "every": 5,
    "max_buys": 2,
    "cooldown_days": 0,
    "stop_pct": None,
    "exit_below_200d_pct": None,
}
UPTREND = {"above_sma_200d": True}


def _c(**changes: Any) -> dict[str, Any]:
    return {**ROTATE, **changes}


CANDIDATES: dict[str, dict[str, Any]] = {
    # --- leaders by different measures of strength
    "leaders_12m": _c(),
    "leaders_6m": _c(rank="return_6m_pct"),
    "leaders_3m": _c(rank="return_3m_pct"),
    "leaders_12_1": _c(rank="return_12_1_pct"),
    "leaders_blend": _c(rank="return_blend_pct"),
    "leaders_per_risk": _c(rank="return_per_risk"),
    "near_high": _c(rank="below_high_pct"),
    # --- how long to hold a leader
    "leaders_exit40": _c(exit_rank_pct=40),
    "leaders_exit80": _c(exit_rank_pct=80),
    "leaders_top10": _c(entry_rank_pct=10),
    "leaders_top30": _c(entry_rank_pct=30),
    "leaders_monthly": _c(every=21),
    # --- protection
    "leaders_no_filter": _c(regime=None),
    "leaders_calm": _c(regime="calm"),
    "leaders_flee": _c(market_exit=True),
    "leaders_blend_flee": _c(rank="return_blend_pct", market_exit=True),
    "leaders_200d": _c(exit_below_200d_pct=3),
    "leaders_200d_wide": _c(exit_below_200d_pct=10),
    "leaders_trail25": _c(trail_pct=25),
    "leaders_stop15": _c(stop_pct=15),
    # --- leave with the market, variations
    "flee_band3": _c(rank="return_blend_pct", market_exit=True, market_exit_band_pct=3),
    "flee_band6": _c(rank="return_blend_pct", market_exit=True, market_exit_band_pct=6),
    "flee_calm": _c(rank="return_blend_pct", market_exit=True, regime="calm"),
    "flee_top10": _c(rank="return_blend_pct", market_exit=True, entry_rank_pct=10),
    "flee_exit80": _c(rank="return_blend_pct", market_exit=True, exit_rank_pct=80),
    "flee_monthly": _c(rank="return_blend_pct", market_exit=True, every=21),
    "flee_12_1": _c(rank="return_12_1_pct", market_exit=True),
    "flee_6m": _c(rank="return_6m_pct", market_exit=True),
    "flee_per_risk": _c(rank="return_per_risk", market_exit=True),
    "flee_trail25": _c(rank="return_blend_pct", market_exit=True, trail_pct=25),
    "flee_random": _c(rank="random", market_exit=True),  # what the market timing alone is worth
    "flee_breadth": _c(regime="breadth", market_exit=True),
    "flee_breadth_band10": _c(regime="breadth", market_exit=True, market_exit_band_pct=10),
    "leaders_breadth": _c(regime="breadth"),
    "flee_distance": _c(regime="distance", market_exit=True),
    "flee_distance_band2": _c(regime="distance", market_exit=True, market_exit_band_pct=2),
    "flee_world": _c(regime="msci_world", market_exit=True),
    "flee_world_band2": _c(regime="msci_world", market_exit=True, market_exit_band_pct=2),
    "flee_sp500": _c(regime="sp500", market_exit=True),
    "flee_world_2x_week": _c(regime="msci_world", market_exit=True, every=3),
    "flee_world_daily": _c(regime="msci_world", market_exit=True, every=1),
    "flee_world_buy_daily": _c(regime="msci_world", market_exit=True, every=1, exit_every=5),  # back in the market sooner, same exits
    "flee_world_buy_daily_one": _c(regime="msci_world", market_exit=True, every=1, exit_every=5, max_buys=1),
    "leaders_buy_daily": _c(every=1, exit_every=5),
    # --- what the agent did unasked in paper runs: leave out leaders whose own trend has broken
    "leaders_intact": _c(min_vs_sma_200d_pct=0),
    "leaders_intact_near_high": _c(criteria={"above_sma_200d": True, "max_below_high_pct": 15}),
    "flee_world_intact": _c(regime="msci_world", market_exit=True, min_vs_sma_200d_pct=0),
    "flee_world_intact_near_high": _c(regime="msci_world", market_exit=True, criteria={"above_sma_200d": True, "max_below_high_pct": 15}),
    # --- without the one-off rockets at the very top of the ranking
    "leaders_skip_top5": _c(skip_top_pct=5, entry_rank_pct=25),
    "flee_world_skip_top5": _c(regime="msci_world", market_exit=True, skip_top_pct=5, entry_rank_pct=25),
    # --- the calendar instead of a price: in the market from November to April
    "leaders_winter": _c(regime="winter", market_exit=True),
    "leaders_brake15": _c(brake_drawdown_pct=15),  # a loss brake on the strategy's own account
    "leaders_brake20": _c(brake_drawdown_pct=20),
    "leaders_brake25": _c(brake_drawdown_pct=25),
    "leaders_brake20_short": _c(brake_drawdown_pct=20, brake_pause_runs=4),
    "flee_world_brake20": _c(regime="msci_world", market_exit=True, brake_drawdown_pct=20),
    "flee_world_after2": _c(regime="msci_world", market_exit=True, market_exit_after_runs=2),  # two weekly reviews in a row
    "flee_world_after3": _c(regime="msci_world", market_exit=True, market_exit_after_runs=3),
    "flee_world_after4": _c(regime="msci_world", market_exit=True, market_exit_after_runs=4),
    "leaders_world": _c(regime="msci_world"),
    # --- other ideas
    "calm_risers": _c(rank="-volatility_annualized_pct", criteria={"min_return_1y_pct": 10, **UPTREND}),
    "breakout": _c(rank="return_6m_pct", criteria={"max_below_high_pct": 3, **UPTREND}, entry_rank_pct=None, exit_rank_pct=None, trail_pct=20),
    "pullback": _c(rank="-return_1m_pct", criteria={"min_return_1y_pct": 20, **UPTREND}, entry_rank_pct=30, exit_rank_pct=None, max_hold_days=60, exit_below_200d_pct=3),
    "dip_20d": _c(rank="-return_1m_pct", criteria=UPTREND, exit_rank_pct=None, max_hold_days=20),
    "dip_target": _c(rank="-return_1m_pct", criteria=UPTREND, exit_rank_pct=None, max_hold_days=40, take_profit_pct=8, stop_pct=10),
    "trend_v2": _c(
        criteria={"min_return_1y_pct": 15, "above_sma_50d": True, "min_above_sma_200d_pct": 3, "max_rsi": 75, "max_below_high_pct": 12},
        entry_rank_pct=None, exit_rank_pct=None, max_buys=1, stop_pct=15, exit_below_200d_pct=3, cooldown_days=20,
    ),  # fmt: skip
    # --- any leader instead of the strongest: how much hangs on the choice within the best fifth
    **{f"leaders_any_{n}": _c(pick=n) for n in (1, 2, 3, 4)},
    **{f"flee_world_any_{n}": _c(regime="msci_world", market_exit=True, pick=n) for n in (1, 2, 3, 4)},
    # --- leaders that do not move together
    "leaders_diverse_40": _c(max_correlation=0.4),
    # --- for an account whose budget does not grow: buy leaders and sell late or never
    "leaders_hold": _c(exit_rank_pct=None),
    "leaders_hold_diverse": _c(exit_rank_pct=None, max_correlation=0.4),
    "leaders_exit90_diverse": _c(exit_rank_pct=90, max_correlation=0.4),
    # --- between rotating and holding: sell by rank only what has not gained (its cost goes back into the budget)
    "rotate_losers": _c(exit_rank_max_gain_pct=0),
    "rotate_losers_diverse": _c(exit_rank_max_gain_pct=0, max_correlation=0.4),
    "rotate_below_25": _c(exit_rank_max_gain_pct=25),
    "rotate_below_100": _c(exit_rank_max_gain_pct=100),
    "rotate_losers_stop25": _c(exit_rank_max_gain_pct=0, stop_pct=25),
    # --- the hold rule with another way to choose what is bought
    "hold_6m": _c(exit_rank_pct=None, stop_pct=25, rank="return_6m_pct"),
    "hold_12_1": _c(exit_rank_pct=None, stop_pct=25, rank="return_12_1_pct"),
    "hold_top10": _c(exit_rank_pct=None, stop_pct=25, entry_rank_pct=10),
    "hold_top50": _c(exit_rank_pct=None, stop_pct=25, entry_rank_pct=50),
    "hold_diverse": _c(exit_rank_pct=None, stop_pct=25, max_correlation=0.4),
    "hold_any_market": _c(exit_rank_pct=None, stop_pct=25, regime=None),
    # --- the same, bought over months instead of weeks: less hangs on the start day (the stop is reviewed at the same rhythm)
    "hold_monthly": _c(exit_rank_pct=None, stop_pct=25, every=21, max_buys=1),
    "hold_quarterly": _c(exit_rank_pct=None, stop_pct=25, every=63, max_buys=1),
    "hold_laggards": _c(exit_rank_pct=None, stop_pct=25, rank="-return_pct"),
    **{f"leaders_hold_stop{n}": _c(exit_rank_pct=None, stop_pct=n) for n in (15, 20, 35, 50)},  # is 25 a lone setting?
    "leaders_hold_stop25": _c(exit_rank_pct=None, stop_pct=25),  # plus a small screen: the momentum-hold template
    # --- the three that held best against 100 random draws in both decades, combined
    "leaders_12_1_diverse": _c(rank="return_12_1_pct", max_correlation=0.4),
    "leaders_12_1_stop15": _c(rank="return_12_1_pct", stop_pct=15),
    "leaders_diverse_stop15": _c(max_correlation=0.4, stop_pct=15),
    "leaders_12_1_diverse_stop15": _c(rank="return_12_1_pct", max_correlation=0.4, stop_pct=15),
    "leaders_12_1_top10": _c(rank="return_12_1_pct", entry_rank_pct=10),
    "leaders_12_1_diverse_top10": _c(rank="return_12_1_pct", max_correlation=0.4, entry_rank_pct=10),
    "leaders_diverse_60": _c(max_correlation=0.6),
    "flee_world_diverse_40": _c(regime="msci_world", market_exit=True, max_correlation=0.4),
    "flee_world_diverse_60": _c(regime="msci_world", market_exit=True, max_correlation=0.6),
    # --- smaller orders for volatile stocks
    "leaders_diverse_calm_25": _c(max_correlation=0.4, target_volatility_pct=25),
    "leaders_diverse_calm_35": _c(max_correlation=0.4, target_volatility_pct=35),
    "flee_world_diverse_calm_25": _c(regime="msci_world", market_exit=True, max_correlation=0.4, target_volatility_pct=25),
    "flee_world_diverse_calm_35": _c(regime="msci_world", market_exit=True, max_correlation=0.4, target_volatility_pct=35),
    # --- controls
    "control_random_hold": _c(rank="random", regime=None, exit_rank_pct=None),
    "control_random_rotate": _c(rank="random"),
}

# Variations of the dividend rules. On real histories the screen is the payment record:
# a yield in a band and payments not below the year before (`min_growth` 0.95).
DIVIDEND: dict[str, dict[str, Any]] = {
    "dividend_shipped": {},
    "dividend_two_buys": {"max_buys": 2},
    "dividend_low_yield": {"min_yield_pct": 1.5, "max_yield_pct": 4.0},
    "dividend_high_yield": {"min_yield_pct": 4.0, "max_yield_pct": 9.0},
    "dividend_growers": {"min_growth": 1.05, "min_yield_pct": 1.5},
    "dividend_fast_growers": {"min_growth": 1.10, "min_yield_pct": 1.0},
    "dividend_uptrend": {"min_vs_sma_200d_pct": 0},
    "dividend_market_filter": {"regime": "trend"},
    "dividend_calm": {"max_volatility_pct": 25},
    "dividend_leaders": {"entry_rank_pct": 40},
    "dividend_leaders_rotate": {"entry_rank_pct": 40, "exit_rank_pct": 80},
    "dividend_growers_leaders": {"min_growth": 1.05, "min_yield_pct": 1.5, "entry_rank_pct": 40, "exit_rank_pct": 80},
    "dividend_laggards": {"rank": "-return_pct", "entry_rank_pct": 40},  # the classic contrarian yield play
    "dividend_flee": {"regime": "trend", "market_exit": True},
}
DIVIDEND = {name: {"max_correlation": None, **params} for name, params in DIVIDEND.items()}  # nothing inherits what a later playbook added
DIVIDEND["dividend_diverse"] = {"max_correlation": 0.4}  # the shipped rule
DIVIDEND["dividend_growers_diverse"] = {"max_correlation": 0.4, "min_growth": 1.05, "min_yield_pct": 1.5}
DIVIDEND["dividend_flee_diverse"] = {"max_correlation": 0.4, "regime": "msci_world", "market_exit": True}
# Variations of the quality-value rules. They need fundamentals: synthetic worlds, or real
# universes from May 2024 (`fetch --fundamentals`, phase reports_2024_25).
QUALITY: dict[str, dict[str, Any]] = {
    "quality_shipped": {},
    "quality_any_price": {"pe_base": 1000},  # quality without the valuation test
    "quality_cheap": {"pe_base": 8, "pe_per_growth_pct": 1.0},
    "quality_low_debt": {"max_debt_years": 2},
    "quality_two_buys": {"max_buys": 2},
    "quality_uptrend": {"min_vs_sma_200d_pct": 0},
    "quality_market_filter": {"regime": "trend"},
    "quality_diverse": {"max_correlation": 0.4},
    "quality_uptrend_diverse": {"min_vs_sma_200d_pct": 0, "max_correlation": 0.4},
}
BY_SLOT = {"momentum-trend": CANDIDATES, "dividend": DIVIDEND, "quality-value": QUALITY}
