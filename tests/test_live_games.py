import unittest

from app.live_games import LiveGameState, LiveScalpModel, SyntheticLiveGameAdapter
from app.models import Market


def sample_market() -> Market:
    return Market(
        exchange="Kalshi Paper",
        ticker="KXNBAGAME-TEST-LAL",
        title="Game 1: Los Angeles L at Oklahoma City Winner?",
        sport="Basketball",
        league="NBA",
        matchup="Los Angeles L at Oklahoma City",
        status="LIVE",
        score="Los Angeles L",
        clock="Q2 05:00",
        venue="Kalshi",
        fair_yes=0.5,
        model_yes=0.5,
        bid_yes=0.38,
        ask_yes=0.39,
        last_yes=0.39,
        volatility=0.02,
        liquidity=4000,
        volume=80000,
        edge_yes=0.0,
        momentum=0.0,
        regime="test",
        notes="test",
        hours_to_close=1.0,
        resolution_bucket="0-6h",
        priority_score=100.0,
        canonical_id="los-angeles-at-oklahoma-city::los-angeles-l",
        outcome="Los Angeles L",
        venue_key="kalshi",
        volume_24h=80000,
        arb_group="los-angeles-at-oklahoma-city",
    )


class LiveGameTests(unittest.TestCase):
    def test_live_game_probability_maps_away_team_to_market_outcome(self) -> None:
        game = LiveGameState(
            provider="test",
            game_id="1",
            sport="Basketball",
            league="NBA",
            home_team="Oklahoma City",
            away_team="Los Angeles L",
            home_score=52,
            away_score=64,
            period=2,
            clock_seconds=300,
            status="LIVE",
        )

        probability, matched_team = game.target_probability(sample_market())

        self.assertEqual(matched_team, "Los Angeles L")
        self.assertGreater(probability, 0.5)

    def test_live_scalp_model_requires_capture_after_friction(self) -> None:
        market = sample_market()
        game = LiveGameState(
            provider="test",
            game_id="1",
            sport="Basketball",
            league="NBA",
            home_team="Oklahoma City",
            away_team="Los Angeles L",
            home_score=52,
            away_score=66,
            period=2,
            clock_seconds=300,
            status="LIVE",
            source_confidence=0.9,
        )
        model = LiveScalpModel()

        signal = model.analyze(market, 0.5, game)

        self.assertTrue(signal.has_live_game)
        self.assertEqual(signal.side, "yes")
        self.assertGreater(signal.raw_edge_cents, 5)
        self.assertGreater(signal.capture_cents, 2)
        self.assertEqual(signal.tone, "ready")

    def test_synthetic_adapter_builds_mlb_winner_games(self) -> None:
        market = sample_market()
        market.ticker = "KXMLBGAME-TEST-NYMCOL-NYM"
        market.title = "New York M vs Colorado Winner?"
        market.matchup = "New York M vs Colorado Winner?"
        market.sport = "Baseball"
        market.league = "MLB"
        market.outcome = "New York M"
        market.hours_to_close = 0.5

        games = SyntheticLiveGameAdapter().step([market])

        self.assertEqual(len(games), 1)
        self.assertEqual(games[0].away_team, "New York M")
        self.assertEqual(games[0].home_team, "Colorado")
        self.assertEqual(games[0].league, "MLB")


if __name__ == "__main__":
    unittest.main()
