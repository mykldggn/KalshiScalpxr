import os
import tempfile
import unittest

from app.engine import TradingEngine
from app.quant import ProbabilityEstimate, build_probability_model


class FakeProbabilityModel:
    def estimate(self, market) -> ProbabilityEstimate:
        return ProbabilityEstimate(
            probability=0.72,
            source="xgboost",
            confidence=0.81,
            notes="test model",
        )

    def status(self) -> dict:
        return {"source": "xgboost", "xgboostEnabled": True, "modelPath": "test.json"}


class TradingEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = TradingEngine()

    def test_snapshot_exposes_kalshi_first_architecture(self) -> None:
        snapshot = self.engine.snapshot()
        adapter_keys = {adapter["key"] for adapter in snapshot["broker"]["adapterStatuses"]}
        self.assertIn("kalshi_primary", adapter_keys)
        self.assertIn("polymarket_gamma", adapter_keys)
        self.assertIn("secondary_scaffold", adapter_keys)
        self.assertFalse(snapshot["arb"]["enabled"])
        self.assertEqual(snapshot["broker"]["executionVenueKey"], "kalshi_primary")
        self.assertGreater(snapshot["arb"]["trackedPairs"], 0)
        self.assertGreater(snapshot["arb"]["readyPairs"], 0)
        self.assertEqual(snapshot["arb"]["executionMode"], "kalshi_paper_polymarket_read_only")
        self.assertIn("canonicalId", snapshot["arb"]["watchlist"][0])
        self.assertIn("readinessScore", snapshot["arb"]["watchlist"][0])
        self.assertIn("nextStep", snapshot["arb"]["watchlist"][0])

    def test_live_scaffold_blocks_execution(self) -> None:
        self.engine.set_mode("live_scaffold")
        with self.assertRaises(RuntimeError):
            self.engine.place_order(
                {
                    "ticker": "NBA-LAL-GSW-WIN",
                    "side": "yes",
                    "action": "buy",
                    "price": 0.55,
                    "quantity": 2,
                }
            )

    def test_emergency_stop_cancels_resting_orders(self) -> None:
        self.engine.place_order(
            {
                "ticker": "NBA-LAL-GSW-WIN",
                "side": "yes",
                "action": "buy",
                "price": 0.10,
                "quantity": 2,
                "postOnly": True,
            }
        )
        self.assertEqual(len([order for order in self.engine.orders if order.status == "resting"]), 1)
        snapshot = self.engine.emergency_stop()
        self.assertTrue(snapshot["risk"]["killSwitch"])
        self.assertEqual(snapshot["summary"]["openOrders"], 0)

    def test_snapshot_lists_newest_fills_and_logs_first(self) -> None:
        first = self.engine.place_order(
            {
                "ticker": "NBA-LAL-GSW-WIN",
                "side": "yes",
                "action": "buy",
                "price": 0.99,
                "quantity": 1,
            }
        )
        second = self.engine.place_order(
            {
                "ticker": "NBA-LAL-GSW-WIN",
                "side": "yes",
                "action": "buy",
                "price": 0.99,
                "quantity": 1,
            }
        )
        self.engine._log("info", "older test event", "test")
        self.engine._log("info", "newer test event", "test")

        snapshot = self.engine.snapshot()

        self.assertEqual(snapshot["fills"][0]["orderId"], second["orderId"])
        self.assertEqual(snapshot["fills"][1]["orderId"], first["orderId"])
        self.assertEqual(snapshot["logs"][0]["message"], "newer test event")

    def test_strategy_no_entry_posts_at_passive_no_bid(self) -> None:
        ticker = "NBA-LAL-GSW-WIN"
        market = self.engine.markets[ticker]
        market.bid_yes = 0.60
        market.ask_yes = 0.64
        market.model_yes = 0.56
        self.engine.live_games.games = []
        self.engine.strategy.enabled = True
        self.engine.strategy.focus_ticker = ticker
        self.engine.strategy.edge_threshold_cents = 1.0
        self.engine.strategy.order_size = 2

        self.engine._run_strategy()

        self.assertEqual(len(self.engine.orders), 1)
        order = self.engine.orders[0]
        self.assertEqual(order.side, "no")
        self.assertEqual(order.action, "buy")
        self.assertAlmostEqual(order.price, 0.36)
        self.assertEqual(order.status, "resting")

    def test_strategy_risk_rejection_does_not_break_loop(self) -> None:
        ticker = "NBA-LAL-GSW-WIN"
        market = self.engine.markets[ticker]
        market.bid_yes = 0.50
        market.ask_yes = 0.52
        market.model_yes = 0.60
        self.engine.strategy.enabled = True
        self.engine.strategy.focus_ticker = ticker
        self.engine.strategy.edge_threshold_cents = 1.0
        self.engine.strategy.order_size = 3
        self.engine.risk.max_position_per_market = 1

        self.engine._run_strategy()

        self.assertEqual(self.engine.orders, [])
        self.assertIn("Strategy order skipped", self.engine.logs[0].message)

    def test_risk_gate_counts_resting_orders_in_projected_exposure(self) -> None:
        ticker = "NBA-LAL-GSW-WIN"
        self.engine.markets[ticker].last_yes = 0.50
        self.engine.risk.max_gross_exposure = 1.1
        self.engine.place_order(
            {
                "ticker": ticker,
                "side": "yes",
                "action": "buy",
                "price": 0.10,
                "quantity": 2,
                "postOnly": True,
            }
        )

        with self.assertRaises(RuntimeError):
            self.engine.place_order(
                {
                    "ticker": ticker,
                    "side": "yes",
                    "action": "buy",
                    "price": 0.10,
                    "quantity": 1,
                    "postOnly": True,
                }
            )

    def test_snapshot_exposes_strategy_and_risk_diagnostics(self) -> None:
        snapshot = self.engine.snapshot()

        self.assertIn("diagnostics", snapshot)
        self.assertIn("strategy", snapshot["diagnostics"])
        self.assertIn("risk", snapshot["diagnostics"])
        self.assertIn("modelLab", snapshot["diagnostics"])
        self.assertIn("liveGames", snapshot["diagnostics"])
        self.assertIn("grossExposurePct", snapshot["diagnostics"]["risk"])
        self.assertIn("proxyBrier", snapshot["diagnostics"]["modelLab"])

    def test_snapshot_exposes_active_bets_and_scalping_suggestions(self) -> None:
        self.engine.place_order(
            {
                "ticker": "NBA-LAL-GSW-WIN",
                "side": "yes",
                "action": "buy",
                "price": 0.99,
                "quantity": 2,
            }
        )

        snapshot = self.engine.snapshot()

        self.assertEqual(snapshot["activeBets"][0]["ticker"], "NBA-LAL-GSW-WIN")
        self.assertIn("timingLabel", snapshot["activeBets"][0])
        self.assertIn("eventProbabilityPct", snapshot["activeBets"][0])
        self.assertIn("matchup", snapshot["activeBets"][0])
        self.assertIn("outcome", snapshot["activeBets"][0])
        self.assertGreater(len(snapshot["scalpingSuggestions"]), 0)
        self.assertIn("passiveEvCents", snapshot["scalpingSuggestions"][0])
        self.assertIn("matchup", snapshot["scalpingSuggestions"][0])
        self.assertIn("outcome", snapshot["scalpingSuggestions"][0])
        self.assertIn("canonicalId", snapshot["scalpingSuggestions"][0])
        self.assertIn("arbReadinessScore", snapshot["scalpingSuggestions"][0])
        self.assertIn("priceHistory", snapshot["markets"][0])
        self.assertIn("fillRisk", snapshot["markets"][0])
        self.assertIn("marketType", snapshot["markets"][0])
        self.assertIn("scalpSignal", snapshot["markets"][0])
        self.assertIn("captureCents", snapshot["markets"][0])
        self.assertIn("consensus", snapshot["markets"][0])
        self.assertIn("orderbookDepth", snapshot["markets"][0])
        self.assertIn("sourceStack", snapshot["markets"][0])
        self.assertIn("whySignal", snapshot["markets"][0])
        self.assertIn("venueComparison", snapshot["markets"][0])
        self.assertIn("marketIntel", snapshot["diagnostics"])

    def test_xgboost_probability_model_feeds_timing_suggestions(self) -> None:
        self.engine.quant_model = FakeProbabilityModel()
        self.engine.live_games.games = []

        snapshot = self.engine.snapshot()
        suggestion = next(item for item in snapshot["scalpingSuggestions"] if item["ticker"] == "NBA-LAL-GSW-WIN")
        market_row = next(item for item in snapshot["markets"] if item["ticker"] == "NBA-LAL-GSW-WIN")

        self.assertEqual(snapshot["broker"]["quantModel"]["source"], "xgboost")
        self.assertIn("xgboost", suggestion["modelSource"])
        self.assertGreater(suggestion["modelProbabilityPct"], 69.0)
        self.assertGreaterEqual(suggestion["modelConfidence"], 0.81)
        self.assertIn("xgboost", market_row["modelSource"])
        self.assertGreater(market_row["modelYes"], 0.69)
        self.assertNotEqual(market_row["edgeYesCents"], 0)

    def test_cross_venue_filter_data_marks_kalshi_polymarket_pairs(self) -> None:
        snapshot = self.engine.snapshot()
        paired = [market for market in snapshot["markets"] if market.get("hasCrossVenue")]

        self.assertGreater(len(paired), 0)
        self.assertTrue(any(market["venueKey"] == "kalshi" for market in paired))
        self.assertIn("sourceCount", paired[0]["consensus"])
        self.assertGreaterEqual(paired[0]["venueComparison"]["venueCount"], 2)

    def test_strategy_entry_uses_quant_probability_model(self) -> None:
        ticker = "NBA-LAL-GSW-WIN"
        market = self.engine.markets[ticker]
        market.bid_yes = 0.50
        market.ask_yes = 0.52
        market.model_yes = 0.51
        self.engine.quant_model = FakeProbabilityModel()
        self.engine.live_games.games = []
        self.engine.strategy.enabled = True
        self.engine.strategy.focus_ticker = ticker
        self.engine.strategy.edge_threshold_cents = 3.0

        self.engine._run_strategy()

        self.assertEqual(len(self.engine.orders), 1)
        self.assertEqual(self.engine.orders[0].side, "yes")
        self.assertEqual(self.engine.orders[0].action, "buy")

    def test_bad_xgboost_model_path_falls_back_to_heuristic(self) -> None:
        previous_enabled = os.environ.get("KALSHI_ENABLE_XGBOOST")
        previous_path = os.environ.get("KALSHI_XGBOOST_MODEL_PATH")
        with tempfile.NamedTemporaryFile() as model_file:
            try:
                os.environ["KALSHI_ENABLE_XGBOOST"] = "true"
                os.environ["KALSHI_XGBOOST_MODEL_PATH"] = model_file.name

                model = build_probability_model()
                status = model.status()
            finally:
                if previous_enabled is None:
                    os.environ.pop("KALSHI_ENABLE_XGBOOST", None)
                else:
                    os.environ["KALSHI_ENABLE_XGBOOST"] = previous_enabled
                if previous_path is None:
                    os.environ.pop("KALSHI_XGBOOST_MODEL_PATH", None)
                else:
                    os.environ["KALSHI_XGBOOST_MODEL_PATH"] = previous_path

        self.assertEqual(status["source"], "heuristic")
        self.assertFalse(status["xgboostEnabled"])
        self.assertIn("Using built-in probability blend", status["notes"])


if __name__ == "__main__":
    unittest.main()
