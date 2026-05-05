import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.adapters import KalshiPaperAdapter


class KalshiAdapterTests(unittest.TestCase):
    def test_step_promotes_live_open_markets_when_sync_succeeds(self) -> None:
        adapter = KalshiPaperAdapter(seed=26)
        seed_markets = adapter.bootstrap_markets()
        sample_events = [
            {
                "category": "Sports",
                "series_ticker": "NBA",
                "title": "Lakers vs Warriors",
                "sub_title": "Western Conference",
                "markets": [
                    {
                        "ticker": "KXNBA-LAL-GSW-WIN",
                        "title": "Will the Lakers win tonight?",
                        "subtitle": "Lakers moneyline",
                        "status": "active",
                        "yes_bid_dollars": "0.47",
                        "yes_ask_dollars": "0.49",
                        "last_price_dollars": "0.48",
                        "volume_fp": "1542.00",
                        "liquidity_dollars": "2200.00",
                        "open_interest_fp": "630.00",
                        "updated_time": "2026-05-04T03:15:00Z",
                        "close_time": "2026-05-04T05:30:00Z",
                    }
                ],
            }
        ]

        with patch.object(adapter, "_fetch_open_events", return_value=sample_events):
            refreshed = adapter.step(seed_markets)

        self.assertIn("KXNBA-LAL-GSW-WIN", refreshed)
        market = refreshed["KXNBA-LAL-GSW-WIN"]
        self.assertEqual(market.matchup, "Lakers vs Warriors")
        self.assertEqual(market.league, "NBA")
        self.assertEqual(market.sport, "Basketball")
        self.assertEqual(market.status, "LIVE")
        self.assertAlmostEqual(market.bid_yes, 0.47)
        self.assertAlmostEqual(market.ask_yes, 0.49)
        self.assertFalse(adapter.using_fallback)
        self.assertEqual(adapter.last_sync_mode, "live_open_markets")

    def test_near_resolution_markets_are_prioritized_over_far_high_volume_markets(self) -> None:
        adapter = KalshiPaperAdapter(seed=26)
        adapter.market_limit = 2
        seed_markets = adapter.bootstrap_markets()
        now = datetime.now(timezone.utc)
        near_close = (now + timedelta(hours=36)).isoformat().replace("+00:00", "Z")
        far_close = (now + timedelta(days=180)).isoformat().replace("+00:00", "Z")
        sample_events = [
            {
                "category": "Sports",
                "series_ticker": "NBA",
                "title": "Near-term game",
                "markets": [
                    {
                        "ticker": "KXNBA-NEAR",
                        "title": "Will the near-term team win?",
                        "subtitle": "Near-term moneyline",
                        "status": "active",
                        "yes_bid_dollars": "0.50",
                        "yes_ask_dollars": "0.52",
                        "last_price_dollars": "0.51",
                        "volume_fp": "100.00",
                        "liquidity_dollars": "0.00",
                        "open_interest_fp": "10.00",
                        "updated_time": now.isoformat().replace("+00:00", "Z"),
                        "close_time": near_close,
                    }
                ],
            },
            {
                "category": "Sports",
                "series_ticker": "NBA",
                "title": "Long-dated franchise market",
                "markets": [
                    {
                        "ticker": "KXNBA-FAR",
                        "title": "Will the far-term outcome happen?",
                        "subtitle": "Long-dated outcome",
                        "status": "active",
                        "yes_bid_dollars": "0.50",
                        "yes_ask_dollars": "0.52",
                        "last_price_dollars": "0.51",
                        "volume_fp": "999999.00",
                        "liquidity_dollars": "0.00",
                        "open_interest_fp": "10000.00",
                        "updated_time": now.isoformat().replace("+00:00", "Z"),
                        "close_time": far_close,
                    }
                ],
            },
        ]

        with patch.object(adapter, "_fetch_open_events", return_value=sample_events):
            refreshed = adapter.step(seed_markets)

        tickers = list(refreshed)
        self.assertEqual(tickers[0], "KXNBA-NEAR")
        self.assertEqual(refreshed["KXNBA-NEAR"].resolution_bucket, "24-48h")
        self.assertGreater(refreshed["KXNBA-NEAR"].priority_score, refreshed["KXNBA-FAR"].priority_score)
        self.assertGreater(refreshed["KXNBA-NEAR"].to_dict()["hoursToClose"], 24)


if __name__ == "__main__":
    unittest.main()
