import unittest

from app.arb import CrossVenueArbPlanner
from app.models import Market


def make_market(ticker: str, venue_key: str, bid: float, ask: float) -> Market:
    exchange_labels = {
        "kalshi": "Kalshi",
        "polymarket": "Polymarket",
        "sportsbook_consensus": "Sportsbook Consensus",
    }
    return Market(
        exchange=exchange_labels.get(venue_key, venue_key.title()),
        ticker=ticker,
        title="Will the Lakers win tonight?",
        sport="Basketball",
        league="NBA",
        matchup="Lakers vs Warriors",
        status="LIVE",
        score="Will the Lakers win tonight?",
        clock="Q4 06:00",
        venue=venue_key,
        fair_yes=(bid + ask) / 2,
        model_yes=(bid + ask) / 2,
        bid_yes=bid,
        ask_yes=ask,
        last_yes=(bid + ask) / 2,
        volatility=0.02,
        liquidity=2500,
        volume=50000,
        edge_yes=0.0,
        momentum=0.0,
        regime="test",
        notes="test",
        hours_to_close=1.0,
        resolution_bucket="0-6h",
        canonical_id="lakers-vs-warriors::will-the-lakers-win-tonight",
        outcome="Will the Lakers win tonight?",
        venue_key=venue_key,
        arb_group="lakers-vs-warriors",
    )


class CrossVenueArbPlannerTests(unittest.TestCase):
    def test_reference_only_markets_do_not_create_ready_pairs(self) -> None:
        planner = CrossVenueArbPlanner()
        kalshi = make_market("NBA-LAL-GSW-WIN", "kalshi", 0.60, 0.62)
        sportsbook = make_market("REF-NBA-LAL-GSW-WIN", "sportsbook_consensus", 0.68, 0.70)

        snapshot = planner.snapshot([kalshi, sportsbook])

        self.assertEqual(snapshot["executionBoundary"], "kalshi_polymarket_only")
        self.assertEqual(snapshot["readyPairs"], 0)
        self.assertEqual(snapshot["referenceOnlyVenueCount"], 1)
        self.assertEqual(snapshot["opportunities"], [])
        self.assertEqual(snapshot["watchlist"][0]["venues"], ["kalshi"])
        self.assertEqual(snapshot["watchlist"][0]["status"], "awaiting_kalshi_polymarket_pair")

    def test_only_kalshi_polymarket_pair_is_ready(self) -> None:
        planner = CrossVenueArbPlanner()
        kalshi = make_market("NBA-LAL-GSW-WIN", "kalshi", 0.64, 0.66)
        polymarket = make_market("POLY-NBA-LAL-GSW-WIN", "polymarket", 0.60, 0.62)

        snapshot = planner.snapshot([kalshi, polymarket])

        self.assertEqual(snapshot["readyPairs"], 1)
        self.assertEqual(snapshot["watchlist"][0]["venues"], ["kalshi", "polymarket"])
        self.assertEqual(snapshot["watchlist"][0]["status"], "mapped")


if __name__ == "__main__":
    unittest.main()
