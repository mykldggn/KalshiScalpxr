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


if __name__ == "__main__":
    unittest.main()
