import unittest

from app.engine import TradingEngine


class TradingEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = TradingEngine()

    def test_snapshot_exposes_kalshi_first_architecture(self) -> None:
        snapshot = self.engine.snapshot()
        adapter_keys = {adapter["key"] for adapter in snapshot["broker"]["adapterStatuses"]}
        self.assertIn("kalshi_primary", adapter_keys)
        self.assertIn("secondary_scaffold", adapter_keys)
        self.assertFalse(snapshot["arb"]["enabled"])
        self.assertEqual(snapshot["broker"]["executionVenueKey"], "kalshi_primary")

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
        self.assertIn("grossExposurePct", snapshot["diagnostics"]["risk"])


if __name__ == "__main__":
    unittest.main()
