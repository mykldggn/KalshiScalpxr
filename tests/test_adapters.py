import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.adapters import KalshiPaperAdapter, PolymarketGammaAdapter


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

        with patch.object(adapter, "_fetch_open_events", return_value=sample_events), patch.object(
            adapter, "_fetch_priority_series_markets", return_value=[]
        ), patch.object(adapter, "_fetch_broad_open_markets", return_value=[]):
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

        with patch.object(adapter, "_fetch_open_events", return_value=sample_events), patch.object(
            adapter, "_fetch_priority_series_markets", return_value=[]
        ), patch.object(adapter, "_fetch_broad_open_markets", return_value=[]):
            refreshed = adapter.step(seed_markets)

        tickers = list(refreshed)
        self.assertEqual(tickers[0], "KXNBA-NEAR")
        self.assertEqual(refreshed["KXNBA-NEAR"].resolution_bucket, "24-48h")
        self.assertGreater(refreshed["KXNBA-NEAR"].priority_score, refreshed["KXNBA-FAR"].priority_score)
        self.assertGreater(refreshed["KXNBA-NEAR"].to_dict()["hoursToClose"], 24)

    def test_priority_series_markets_are_merged_into_live_snapshot(self) -> None:
        adapter = KalshiPaperAdapter(seed=26)
        adapter.market_limit = 3
        seed_markets = adapter.bootstrap_markets()
        now = datetime.now(timezone.utc)
        game_close = (now + timedelta(hours=5)).isoformat().replace("+00:00", "Z")
        far_close = (now + timedelta(days=180)).isoformat().replace("+00:00", "Z")
        sample_events = [
            {
                "category": "Sports",
                "series_ticker": "KXSPORTSOWNERLBJ",
                "title": "Long-dated franchise market",
                "markets": [
                    {
                        "ticker": "KXSPORTSOWNERLBJ-30",
                        "title": "Will LeBron James be a majority owner before 2030?",
                        "subtitle": "Before 2030",
                        "status": "active",
                        "yes_bid_dollars": "0.05",
                        "yes_ask_dollars": "0.14",
                        "last_price_dollars": "0.14",
                        "volume_fp": "999999.00",
                        "liquidity_dollars": "0.00",
                        "updated_time": now.isoformat().replace("+00:00", "Z"),
                        "close_time": far_close,
                    }
                ],
            }
        ]
        priority_markets = [
            {
                "ticker": "KXNBAGAME-26MAY05LALOKC-OKC",
                "event_ticker": "KXNBAGAME-26MAY05LALOKC",
                "title": "Game 1: Los Angeles L at Oklahoma City Winner?",
                "yes_sub_title": "Oklahoma City",
                "status": "active",
                "yes_bid_dollars": "0.87",
                "yes_ask_dollars": "0.88",
                "last_price_dollars": "0.87",
                "volume_fp": "713323.52",
                "liquidity_dollars": "0.00",
                "updated_time": now.isoformat().replace("+00:00", "Z"),
                "expected_expiration_time": game_close,
                "close_time": far_close,
            }
        ]

        with patch.object(adapter, "_fetch_open_events", return_value=sample_events), patch.object(
            adapter, "_fetch_priority_series_markets", return_value=priority_markets
        ), patch.object(adapter, "_fetch_broad_open_markets", return_value=[]):
            refreshed = adapter.step(seed_markets)

        self.assertIn("KXNBAGAME-26MAY05LALOKC-OKC", refreshed)
        game_market = refreshed["KXNBAGAME-26MAY05LALOKC-OKC"]
        self.assertEqual(game_market.league, "NBA")
        self.assertEqual(game_market.sport, "Basketball")
        self.assertEqual(game_market.score, "Oklahoma City")
        self.assertEqual(game_market.resolution_bucket, "0-6h")
        self.assertEqual(list(refreshed)[0], "KXNBAGAME-26MAY05LALOKC-OKC")

    def test_broad_open_markets_are_normalized_into_non_sports_categories(self) -> None:
        adapter = KalshiPaperAdapter(seed=26)
        adapter.market_limit = 4
        seed_markets = adapter.bootstrap_markets()
        now = datetime.now(timezone.utc)
        close_time = (now + timedelta(hours=12)).isoformat().replace("+00:00", "Z")
        broad_markets = [
            {
                "ticker": "KXBTC-26MAY05-100000",
                "event_ticker": "KXBTC-26MAY05",
                "title": "Will Bitcoin be above $100,000 today?",
                "yes_sub_title": "Above $100,000",
                "status": "active",
                "yes_bid_dollars": "0.43",
                "yes_ask_dollars": "0.46",
                "last_price_dollars": "0.45",
                "volume_fp": "45000.00",
                "volume_24h_fp": "8000.00",
                "liquidity_dollars": "900.00",
                "updated_time": now.isoformat().replace("+00:00", "Z"),
                "expected_expiration_time": close_time,
            }
        ]

        with patch.object(adapter, "_fetch_open_events", return_value=[]), patch.object(
            adapter, "_fetch_priority_series_markets", return_value=[]
        ), patch.object(adapter, "_fetch_broad_open_markets", return_value=broad_markets):
            refreshed = adapter.step(seed_markets)

        self.assertIn("KXBTC-26MAY05-100000", refreshed)
        market = refreshed["KXBTC-26MAY05-100000"]
        self.assertEqual(market.sport, "Crypto")
        self.assertEqual(market.volume_24h, 8000)
        self.assertTrue(market.canonical_id)
        self.assertEqual(market.venue_key, "kalshi")

    def test_polymarket_gamma_market_is_normalized_for_arb_scanning(self) -> None:
        adapter = PolymarketGammaAdapter(seed=26)
        now = datetime.now(timezone.utc)
        close_time = (now + timedelta(hours=8)).isoformat().replace("+00:00", "Z")
        row = {
            "id": "12345",
            "slug": "lakers-warriors",
            "question": "Will the Lakers win tonight?",
            "outcomes": '["Yes","No"]',
            "outcomePrices": '["0.62","0.38"]',
            "clobTokenIds": '["111","222"]',
            "bestBid": "0.61",
            "bestAsk": "0.63",
            "active": True,
            "category": "NBA",
            "volumeNum": "12000",
            "volume24hr": "3400",
            "liquidityNum": "5500",
            "endDateIso": close_time,
        }

        market = adapter._normalize_market(row, {})

        self.assertIsNotNone(market)
        assert market is not None
        self.assertTrue(market.ticker.startswith("POLY-"))
        self.assertEqual(market.exchange, "Polymarket")
        self.assertEqual(market.venue_key, "polymarket")
        self.assertEqual(market.sport, "Basketball")
        self.assertEqual(market.league, "NBA")
        self.assertAlmostEqual(market.bid_yes, 0.61)
        self.assertAlmostEqual(market.ask_yes, 0.63)
        self.assertEqual(market.volume, 12000)
        self.assertIn("Public Polymarket Gamma market feed", market.notes)


if __name__ == "__main__":
    unittest.main()
