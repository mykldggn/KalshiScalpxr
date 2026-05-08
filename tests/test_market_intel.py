import unittest

from app.market_intel import MarketIntelligenceHub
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


class MarketIntelligenceTests(unittest.TestCase):
    def test_consensus_marks_cross_venue_group(self) -> None:
        hub = MarketIntelligenceHub()
        kalshi = make_market("NBA-LAL-GSW-WIN", "kalshi", 0.60, 0.62)
        poly = make_market("POLY-NBA-LAL-GSW-WIN", "polymarket", 0.64, 0.66)

        hub.step([kalshi, poly])
        consensus = hub.consensus_for(kalshi)
        depth = hub.depth_for(kalshi)
        stack = hub.source_stack_for(kalshi, None, consensus, depth)
        comparison = hub.venue_comparison_for(kalshi)

        self.assertTrue(consensus["hasCrossVenue"])
        self.assertEqual(consensus["venueCount"], 2)
        self.assertGreater(consensus["fairProbability"], 0.61)
        self.assertIn(depth["quality"], {"thin", "usable", "deep"})
        self.assertIn(stack["qualityLabel"], {"thin", "usable", "strong"})
        self.assertTrue(comparison["hasCrossVenue"])
        self.assertEqual(len(comparison["rows"]), 2)

    def test_reference_odds_do_not_create_actionable_cross_venue_group(self) -> None:
        hub = MarketIntelligenceHub()
        kalshi = make_market("NBA-LAL-GSW-WIN", "kalshi", 0.60, 0.62)
        sportsbook = make_market("REF-NBA-LAL-GSW-WIN", "sportsbook_consensus", 0.66, 0.68)

        hub.step([kalshi, sportsbook])
        consensus = hub.consensus_for(kalshi)
        comparison = hub.venue_comparison_for(kalshi)
        depth = hub.depth_for(kalshi)
        stack = hub.source_stack_for(kalshi, None, consensus, depth)

        self.assertFalse(consensus["hasCrossVenue"])
        self.assertEqual(consensus["venues"], ["kalshi"])
        self.assertEqual(consensus["venueCount"], 1)
        self.assertEqual(consensus["referenceCount"], 1)
        self.assertEqual(consensus["referenceVenues"], ["sportsbook_consensus"])
        self.assertEqual(consensus["executionBoundary"], "kalshi_polymarket_only")
        self.assertGreater(consensus["fairProbability"], 0.61)
        self.assertFalse(comparison["hasCrossVenue"])
        self.assertEqual([row["venueKey"] for row in comparison["rows"]], ["kalshi"])
        self.assertTrue(any(source["key"] == "reference_odds" for source in stack["sources"]))


if __name__ == "__main__":
    unittest.main()
