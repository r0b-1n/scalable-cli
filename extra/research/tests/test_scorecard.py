"""The scorecard reads the journal: gains against the ETF bought on the same days, ratings by score."""

import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sc_research import scorecard
from sc_research.journal import Journal

A, B = "US0378331005", "DE0007164600"
DAY = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
ETF = [(DAY + dt.timedelta(days=d), 100.0 + d) for d in range(0, 101)]  # 100 on day 0, 200 on day 100


class ScorecardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.j = Journal(Path(tmp.name) / "journal.sqlite3", "paper:test")

    def on(self, day: int):
        return mock.patch("sc_research.journal.now_iso", lambda: (DAY + dt.timedelta(days=day)).isoformat(timespec="seconds"))

    def card(self, **prices):
        quote = lambda isin: prices.get(isin)  # noqa: E731
        return scorecard.build(self.j, quote, quote, ETF, now=DAY + dt.timedelta(days=100))

    def test_money_is_compared_with_the_etf_bought_and_sold_on_the_same_days(self):
        with self.on(0):
            pid = self.j.add_proposal(strategy_id="s1", side="buy", isin=A, rationale="r", amount="1000")
            self.j.add_order(proposal_id=pid, strategy_id="s1", isin=A, order_id="o1", side="buy", shares=10, price=100, notional=1000)
        with self.on(50):
            self.j.add_order(proposal_id=pid, strategy_id="s1", isin=A, order_id="o2", side="sell", shares=5, price=120, notional=600)
        row = self.card(**{A: 130.0})["money"][0]
        self.assertEqual((row["realised_eur"], row["unrealised_eur"], row["gain_eur"], row["invested_eur"]), (100.0, 150.0, 250.0, 500.0))
        # 1000 EUR in the ETF from 100 to 200 gain 1000; the 600 taken out at 150 would have gained 200 more.
        self.assertEqual(row["etf_instead_gain_eur"], 800.0)
        self.assertEqual(self.card()["money"][0]["positions_without_price"], [A])

    def test_ratings_are_grouped_by_score_and_set_against_the_etf(self):
        rating = {"strategy_id": "s1", "confidence": 0.5, "horizon": "1y", "thesis": "t", "kill_criteria": ["k"], "sources": ["s"], "currency": "EUR"}
        with self.on(0):
            self.j.add_rating(**rating, isin=A, score=5, price=100.0)
            self.j.add_rating(**rating, isin=B, score=5, price=50.0)
            self.j.add_rating(**rating, isin=B, score=2, price=None)
        card = self.card(**{A: 300.0, B: 40.0})
        self.assertEqual(card["ratings_without_price"], 1)
        (five,) = card["ratings"]
        self.assertEqual((five["score"], five["ratings"], five["mean_return_pct"], five["up_pct"], five["mean_age_days"]), (5, 2, 90.0, 50, 100))
        self.assertEqual(five["mean_vs_etf_pct"], -10.0)  # the ETF doubled meanwhile


if __name__ == "__main__":
    unittest.main()
