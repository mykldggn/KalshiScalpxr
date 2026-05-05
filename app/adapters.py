from __future__ import annotations

import asyncio
import base64
import json
import os
import random
import threading
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from .models import Market, clamp, now_iso


def _to_float(value: Any, default: float = 0.0) -> float:
    if value in (None, ""):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value: Any, default: int = 0) -> int:
    return int(round(_to_float(value, float(default))))


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _format_close_label(close_time: str | None, status: str) -> str:
    close_dt = _parse_iso(close_time)
    if close_dt is None:
        return status.upper()
    return f"Closes {close_dt.strftime('%b %d %I:%M %p UTC')}"


def _hours_until_close(close_time: str | None, now: datetime | None = None) -> float | None:
    close_dt = _parse_iso(close_time)
    if close_dt is None:
        return None
    current = now or datetime.now(timezone.utc)
    return max(0.0, (close_dt - current).total_seconds() / 3600)


def _resolution_bucket(hours_to_close: float | None) -> str:
    if hours_to_close is None:
        return "unknown"
    if hours_to_close <= 6:
        return "0-6h"
    if hours_to_close <= 24:
        return "6-24h"
    if hours_to_close <= 48:
        return "24-48h"
    if hours_to_close <= 168:
        return "2-7d"
    return ">7d"


def _resolution_urgency_score(hours_to_close: float | None) -> float:
    if hours_to_close is None:
        return 0.0
    if hours_to_close <= 6:
        return 130.0
    if hours_to_close <= 24:
        return 125.0
    if hours_to_close <= 48:
        return 115.0
    if hours_to_close <= 168:
        return 60.0
    return 10.0


def _market_priority_score(
    hours_to_close: float | None,
    volume: int,
    liquidity: int,
    spread: float,
) -> float:
    urgency = _resolution_urgency_score(hours_to_close)
    volume_score = min(25.0, max(0.0, volume / 1000))
    liquidity_score = min(20.0, max(0.0, liquidity / 500))
    spread_score = max(0.0, 20.0 - (spread * 100))
    return round(urgency + volume_score + liquidity_score + spread_score, 2)


def _league_from_text(*parts: str) -> str:
    text = " ".join(part for part in parts if part).upper()
    league_aliases = (
        "NBA",
        "WNBA",
        "MLB",
        "NHL",
        "NFL",
        "NCAAB",
        "NCAAF",
        "MLS",
        "EPL",
        "UEFA",
        "ATP",
        "WTA",
        "PGA",
        "UFC",
        "NASCAR",
        "F1",
    )
    for alias in league_aliases:
        if alias in text:
            return alias
    return ""


def _sport_from_league(league: str, category: str) -> str:
    category_name = category or "Sports"
    league_name = (league or "").upper()
    if league_name in {"NBA", "WNBA", "NCAAB"}:
        return "Basketball"
    if league_name in {"MLB"}:
        return "Baseball"
    if league_name in {"NHL"}:
        return "Hockey"
    if league_name in {"NFL", "NCAAF"}:
        return "Football"
    if league_name in {"MLS", "EPL", "UEFA"}:
        return "Soccer"
    if league_name in {"ATP", "WTA"}:
        return "Tennis"
    if league_name in {"PGA"}:
        return "Golf"
    if league_name in {"UFC"}:
        return "MMA"
    if league_name in {"NASCAR", "F1"}:
        return "Motorsport"
    return category_name or "Sports"


class KalshiTickerSocketClient:
    def __init__(self, api_key_id: str, private_key_path: str, use_demo: bool = False) -> None:
        self.api_key_id = api_key_id.strip()
        self.private_key_path = Path(private_key_path).expanduser()
        self.ws_url = (
            "wss://demo-api.kalshi.co/trade-api/ws/v2"
            if use_demo
            else "wss://api.elections.kalshi.com/trade-api/ws/v2"
        )
        self.enabled = bool(self.api_key_id and self.private_key_path)
        self.connected = False
        self.last_error = ""
        self.last_event_at = ""
        self.last_connect_at = ""
        self._pending_updates: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        if not self.enabled:
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="kalshi-ws", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def drain_updates(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            updates = dict(self._pending_updates)
            self._pending_updates.clear()
        return updates

    def snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "connected": self.connected,
            "lastError": self.last_error,
            "lastEventAt": self.last_event_at,
            "lastConnectAt": self.last_connect_at,
        }

    def _run(self) -> None:
        try:
            asyncio.run(self._run_async())
        except Exception as exc:  # pragma: no cover - defensive background guard
            self.connected = False
            self.last_error = str(exc)

    async def _run_async(self) -> None:
        try:
            import websockets
        except ImportError as exc:  # pragma: no cover - environment dependent
            self.last_error = f"Missing websocket dependency: {exc}"
            return
        backoff = 1
        while not self._stop_event.is_set():
            try:
                headers = self._create_headers()
                async with websockets.connect(
                    self.ws_url,
                    additional_headers=headers,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=5,
                    max_size=2**20,
                ) as websocket:
                    self.connected = True
                    self.last_connect_at = now_iso()
                    self.last_error = ""
                    backoff = 1
                    await websocket.send(
                        json.dumps(
                            {
                                "id": 1,
                                "cmd": "subscribe",
                                "params": {"channels": ["ticker"]},
                            }
                        )
                    )
                    while not self._stop_event.is_set():
                        raw_message = await asyncio.wait_for(websocket.recv(), timeout=5)
                        self._handle_message(raw_message)
            except asyncio.TimeoutError:
                continue
            except Exception as exc:  # pragma: no cover - external service dependent
                self.connected = False
                self.last_error = str(exc)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 30)
            finally:
                self.connected = False

    def _handle_message(self, raw_message: str) -> None:
        payload = json.loads(raw_message)
        message_type = payload.get("type")
        if message_type == "ticker":
            msg = payload.get("msg") or {}
            ticker = str(msg.get("market_ticker") or "")
            if ticker:
                with self._lock:
                    self._pending_updates[ticker] = msg
                self.last_event_at = str(msg.get("time") or now_iso())
        elif message_type == "error":
            self.last_error = str((payload.get("msg") or {}).get("msg") or "Unknown WebSocket error")

    def _create_headers(self) -> dict[str, str]:
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(f"Missing cryptography dependency: {exc}") from exc
        with self.private_key_path.open("rb") as key_file:
            private_key = serialization.load_pem_private_key(key_file.read(), password=None)
        timestamp = str(int(time.time() * 1000))
        message = f"{timestamp}GET/trade-api/ws/v2".encode("utf-8")
        signature = private_key.sign(
            message,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.DIGEST_LENGTH,
            ),
            hashes.SHA256(),
        )
        return {
            "Content-Type": "application/json",
            "KALSHI-ACCESS-KEY": self.api_key_id,
            "KALSHI-ACCESS-SIGNATURE": base64.b64encode(signature).decode("utf-8"),
            "KALSHI-ACCESS-TIMESTAMP": timestamp,
        }


class VenueAdapter(ABC):
    key: str
    label: str

    @abstractmethod
    def bootstrap_markets(self) -> dict[str, Market]:
        raise NotImplementedError

    @abstractmethod
    def step(self, markets: dict[str, Market]) -> dict[str, Market]:
        raise NotImplementedError

    @abstractmethod
    def status(self) -> dict:
        raise NotImplementedError

    def close(self) -> None:
        return None


class KalshiPaperAdapter(VenueAdapter):
    key = "kalshi_primary"
    label = "Kalshi Paper"

    def __init__(self, seed: int = 26) -> None:
        self.random = random.Random(seed)
        self.public_base_url = os.getenv("KALSHI_PUBLIC_BASE_URL", "https://api.elections.kalshi.com").rstrip("/")
        self.refresh_interval_seconds = max(10, int(os.getenv("KALSHI_REFRESH_SECONDS", "30")))
        self.market_limit = max(8, min(120, int(os.getenv("KALSHI_OPEN_MARKET_LIMIT", "36"))))
        self.event_page_limit = max(1, min(12, int(os.getenv("KALSHI_EVENT_PAGE_LIMIT", "8"))))
        self.ws_enabled = os.getenv("KALSHI_ENABLE_WS", "true").lower() not in {"0", "false", "no"}
        self.ws_client = KalshiTickerSocketClient(
            api_key_id=os.getenv("KALSHI_API_KEY_ID", ""),
            private_key_path=os.getenv("KALSHI_PRIVATE_KEY_PATH", ""),
            use_demo=os.getenv("KALSHI_USE_DEMO", "false").lower() in {"1", "true", "yes"},
        )
        self.last_sync_monotonic = 0.0
        self.last_sync_at = ""
        self.last_sync_mode = "sync_pending"
        self.last_sync_error = ""
        self.using_fallback = True
        self.market_specs = [
            {
                "ticker": "NBA-LAL-GSW-WIN",
                "title": "Will the Lakers win tonight?",
                "sport": "Basketball",
                "league": "NBA",
                "matchup": "Lakers vs Warriors",
                "score_a": 91,
                "score_b": 87,
                "clock_seconds": 7 * 60 + 18,
                "period": "Q4",
                "venue": "Los Angeles",
                "fair_yes": 0.61,
                "bias": 0.028,
                "volatility": 0.028,
                "liquidity": 86,
                "regime": "Closing rotation",
                "notes": "Late-game possession value is amplifying micro moves.",
            },
            {
                "ticker": "MLB-NYY-BOS-WIN",
                "title": "Will the Yankees win this game?",
                "sport": "Baseball",
                "league": "MLB",
                "matchup": "Yankees vs Red Sox",
                "score_a": 3,
                "score_b": 2,
                "clock_seconds": 7 * 60,
                "period": "Top 8th",
                "venue": "Boston",
                "fair_yes": 0.57,
                "bias": -0.014,
                "volatility": 0.022,
                "liquidity": 74,
                "regime": "Bullpen leverage",
                "notes": "Market is twitchy on every pitching change.",
            },
            {
                "ticker": "EPL-ARS-MCI-WIN",
                "title": "Will Arsenal win in regulation?",
                "sport": "Soccer",
                "league": "Premier League",
                "matchup": "Arsenal vs Manchester City",
                "score_a": 1,
                "score_b": 1,
                "clock_seconds": 24 * 60 + 12,
                "period": "2H",
                "venue": "London",
                "fair_yes": 0.46,
                "bias": 0.021,
                "volatility": 0.018,
                "liquidity": 68,
                "regime": "Tight midfield battle",
                "notes": "Edge pulses when tempo shifts after corners and cards.",
            },
            {
                "ticker": "NHL-NYR-CAR-WIN",
                "title": "Will the Rangers win in regulation?",
                "sport": "Hockey",
                "league": "NHL",
                "matchup": "Rangers vs Hurricanes",
                "score_a": 2,
                "score_b": 2,
                "clock_seconds": 12 * 60 + 4,
                "period": "3rd",
                "venue": "New York",
                "fair_yes": 0.52,
                "bias": 0.008,
                "volatility": 0.025,
                "liquidity": 64,
                "regime": "High-event ice",
                "notes": "Back-and-forth shifts are widening the spread.",
            },
            {
                "ticker": "NFL-KC-BUF-WIN",
                "title": "Will Kansas City win tonight?",
                "sport": "Football",
                "league": "NFL",
                "matchup": "Chiefs vs Bills",
                "score_a": 20,
                "score_b": 17,
                "clock_seconds": 10 * 60 + 33,
                "period": "Q3",
                "venue": "Kansas City",
                "fair_yes": 0.59,
                "bias": 0.017,
                "volatility": 0.03,
                "liquidity": 92,
                "regime": "Drive-to-drive swings",
                "notes": "Price responds sharply to third-down win probability.",
            },
            {
                "ticker": "WNBA-LVA-NYL-WIN",
                "title": "Will Las Vegas win tonight?",
                "sport": "Basketball",
                "league": "WNBA",
                "matchup": "Aces vs Liberty",
                "score_a": 68,
                "score_b": 70,
                "clock_seconds": 5 * 60 + 27,
                "period": "Q4",
                "venue": "New York",
                "fair_yes": 0.44,
                "bias": -0.011,
                "volatility": 0.032,
                "liquidity": 56,
                "regime": "Late comeback script",
                "notes": "Thin book but clean one-tick opportunities.",
            },
        ]

    def bootstrap_markets(self) -> dict[str, Market]:
        self.last_sync_mode = "sync_pending"
        if self.ws_enabled and self.ws_client.enabled:
            self.ws_client.start()
        synthetic_markets = [self._build_synthetic_market(item) for item in self.market_specs]
        return self._rank_markets(synthetic_markets)

    def step(self, markets: dict[str, Market]) -> dict[str, Market]:
        maybe_live = self._maybe_refresh_live_markets(markets)
        if maybe_live is not None:
            self._apply_realtime_updates(maybe_live)
            return maybe_live
        self._apply_realtime_updates(markets)
        if self.using_fallback:
            self._step_synthetic(markets)
        return markets

    def force_refresh(self, markets: dict[str, Market]) -> dict[str, Market] | None:
        self.last_sync_monotonic = 0.0
        refreshed = self._maybe_refresh_live_markets(markets)
        if refreshed is not None:
            self._apply_realtime_updates(refreshed)
        return refreshed

    def _half_spread(self, volatility: float, liquidity: int) -> float:
        return clamp(0.008 + volatility * 0.25 + (100 - liquidity) / 7000, 0.006, 0.03)

    def _clock_label(self, period: str, seconds_left: int) -> str:
        minutes = max(0, seconds_left) // 60
        seconds = max(0, seconds_left) % 60
        return f"{period} {minutes:02d}:{seconds:02d}"

    def _build_synthetic_market(self, item: dict[str, Any]) -> Market:
        fair_yes = clamp(item["fair_yes"], 0.05, 0.95)
        half_spread = self._half_spread(item["volatility"], item["liquidity"])
        bid = clamp(fair_yes - half_spread, 0.01, 0.98)
        ask = clamp(fair_yes + half_spread, bid + 0.01, 0.99)
        hours_to_close = max(0.0, item["clock_seconds"] / 3600)
        close_time = (datetime.now(timezone.utc) + timedelta(hours=hours_to_close)).isoformat()
        volume = 210 + self.random.randint(0, 220)
        return Market(
            exchange=self.label,
            ticker=item["ticker"],
            title=item["title"],
            sport=item["sport"],
            league=item["league"],
            matchup=item["matchup"],
            status="LIVE",
            score=f"{item['score_a']}-{item['score_b']}",
            clock=self._clock_label(item["period"], item["clock_seconds"]),
            venue=item["venue"],
            fair_yes=fair_yes,
            model_yes=clamp(fair_yes + item["bias"], 0.02, 0.98),
            bid_yes=bid,
            ask_yes=ask,
            last_yes=round((bid + ask) / 2, 4),
            volatility=item["volatility"],
            liquidity=item["liquidity"],
            volume=volume,
            edge_yes=clamp(item["bias"], -0.08, 0.08),
            momentum=0.0,
            regime=item["regime"],
            notes=item["notes"],
            close_time=close_time,
            hours_to_close=hours_to_close,
            resolution_bucket=_resolution_bucket(hours_to_close),
            priority_score=_market_priority_score(hours_to_close, volume, item["liquidity"], ask - bid),
        )

    def _step_synthetic(self, markets: dict[str, Market]) -> None:
        for spec in self.market_specs:
            market = markets.get(spec["ticker"])
            if market is None:
                continue
            score_a, score_b = map(int, market.score.split("-"))
            game_swing = self.random.gauss(0, spec["volatility"] * 0.35)
            clock_pressure = 0.004 if spec["period"] in {"Q4", "3rd", "Top 8th", "2H"} else 0.002
            market.fair_yes = clamp(market.fair_yes + game_swing, 0.03, 0.97)
            market.model_yes = clamp(
                market.fair_yes + spec["bias"] + self.random.gauss(0, spec["volatility"] * 0.18),
                0.02,
                0.98,
            )
            if self.random.random() < 0.14:
                if market.sport in {"Basketball", "Football"}:
                    score_a += self.random.choice([0, 2, 3])
                    score_b += self.random.choice([0, 2, 3])
                elif market.sport == "Baseball":
                    score_a += self.random.choice([0, 1])
                    score_b += self.random.choice([0, 1])
                elif market.sport == "Soccer":
                    score_a += self.random.choice([0, 0, 1])
                    score_b += self.random.choice([0, 0, 1])
                else:
                    score_a += self.random.choice([0, 1])
                    score_b += self.random.choice([0, 1])
            market.score = f"{score_a}-{score_b}"
            score_delta = score_a - score_b
            market.fair_yes = clamp(market.fair_yes + score_delta * clock_pressure, 0.03, 0.97)
            market.edge_yes = clamp(market.model_yes - market.fair_yes, -0.09, 0.09)
            market.momentum = round((market.edge_yes * 100) + self.random.gauss(0, 1.2), 2)
            mid = clamp(market.fair_yes + self.random.gauss(0, spec["volatility"] * 0.15), 0.03, 0.97)
            half_spread = self._half_spread(spec["volatility"], spec["liquidity"])
            market.bid_yes = clamp(mid - half_spread, 0.01, 0.98)
            market.ask_yes = clamp(mid + half_spread, market.bid_yes + 0.01, 0.99)
            market.last_yes = clamp(
                self.random.uniform(market.bid_yes, market.ask_yes),
                market.bid_yes,
                market.ask_yes,
            )
            market.volume += self.random.randint(1, 8)
            spec["clock_seconds"] = max(0, spec["clock_seconds"] - self.random.randint(12, 28))
            market.clock = self._clock_label(spec["period"], spec["clock_seconds"])
            market.hours_to_close = max(0.0, spec["clock_seconds"] / 3600)
            market.close_time = (datetime.now(timezone.utc) + timedelta(hours=market.hours_to_close)).isoformat()
            market.resolution_bucket = _resolution_bucket(market.hours_to_close)
            market.priority_score = _market_priority_score(
                market.hours_to_close,
                market.volume,
                market.liquidity,
                market.ask_yes - market.bid_yes,
            )
            market.updated_at = now_iso()

    def _maybe_refresh_live_markets(self, markets: dict[str, Market]) -> dict[str, Market] | None:
        now = time.monotonic()
        if self.last_sync_monotonic and now - self.last_sync_monotonic < self.refresh_interval_seconds:
            return None
        self.last_sync_monotonic = now
        try:
            open_events = self._fetch_open_events()
            live_markets = self._normalize_open_events(open_events, markets)
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            self.last_sync_error = str(exc)
            self.last_sync_mode = "synthetic_fallback" if self.using_fallback else "live_stale"
            return None
        if not live_markets:
            self.last_sync_error = "Kalshi returned no open sports markets."
            self.last_sync_mode = "synthetic_fallback" if self.using_fallback else "live_stale"
            return None
        self.last_sync_at = now_iso()
        self.last_sync_error = ""
        self.last_sync_mode = "live_open_markets"
        self.using_fallback = False
        return live_markets

    def _apply_realtime_updates(self, markets: dict[str, Market]) -> None:
        if not self.ws_enabled or not self.ws_client.enabled:
            return
        for ticker, update in self.ws_client.drain_updates().items():
            market = markets.get(ticker)
            if market is None:
                continue
            bid_yes = _to_float(update.get("yes_bid_dollars"), market.bid_yes)
            ask_yes = _to_float(update.get("yes_ask_dollars"), market.ask_yes)
            if bid_yes <= 0 and ask_yes <= 0:
                continue
            if bid_yes <= 0:
                bid_yes = clamp(ask_yes - 0.01, 0.01, 0.98)
            if ask_yes <= 0:
                ask_yes = clamp(bid_yes + 0.01, bid_yes + 0.01, 0.99)
            if ask_yes <= bid_yes:
                ask_yes = clamp(bid_yes + 0.01, bid_yes + 0.01, 0.99)
            last_yes = _to_float(update.get("price_dollars"), market.last_yes)
            market.bid_yes = clamp(bid_yes, 0.01, 0.98)
            market.ask_yes = clamp(ask_yes, market.bid_yes + 0.01, 0.99)
            market.last_yes = clamp(last_yes or ((market.bid_yes + market.ask_yes) / 2), 0.01, 0.99)
            market.fair_yes = clamp((market.bid_yes + market.ask_yes) / 2, 0.01, 0.99)
            market.model_yes = clamp(market.fair_yes + clamp((market.last_yes - market.fair_yes) * 0.25, -0.02, 0.02), 0.01, 0.99)
            market.edge_yes = market.model_yes - market.fair_yes
            market.momentum = round((market.last_yes - market.fair_yes) * 100, 2)
            market.volume = _to_int(update.get("volume_fp"), market.volume)
            market.liquidity = _to_int(update.get("dollar_open_interest"), market.liquidity)
            market.hours_to_close = _hours_until_close(market.close_time)
            market.resolution_bucket = _resolution_bucket(market.hours_to_close)
            market.priority_score = _market_priority_score(
                market.hours_to_close,
                market.volume,
                market.liquidity,
                market.ask_yes - market.bid_yes,
            )
            market.updated_at = str(update.get("time") or now_iso())
            market.regime = "Live ticker stream"
            market.notes = "Authenticated Kalshi ticker updates are active."
        if self.ws_client.connected and not self.using_fallback:
            self.last_sync_mode = "live_ws_active"

    def _fetch_open_events(self) -> list[dict[str, Any]]:
        cursor = ""
        all_events: list[dict[str, Any]] = []
        pages = 0
        sports_market_count = 0
        target_sports_markets = max(self.market_limit * 4, 120)
        while True:
            params = {
                "status": "open",
                "with_nested_markets": "true",
                "limit": 50,
            }
            if cursor:
                params["cursor"] = cursor
            url = f"{self.public_base_url}/trade-api/v2/events?{urlencode(params)}"
            with urlopen(url, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
            page = payload.get("events", [])
            all_events.extend(page)
            pages += 1
            sports_market_count += sum(
                len(event.get("markets") or [])
                for event in page
                if str(event.get("category", "")).lower() == "sports"
            )
            cursor = payload.get("cursor") or ""
            if not cursor or pages >= self.event_page_limit or sports_market_count >= target_sports_markets:
                break
        return all_events

    def _rank_markets(self, markets: list[Market]) -> dict[str, Market]:
        ranked = sorted(
            markets,
            key=lambda market: (
                market.priority_score,
                -(market.hours_to_close if market.hours_to_close is not None else 10_000),
                market.volume,
                market.liquidity,
            ),
            reverse=True,
        )
        return {market.ticker: market for market in ranked[: self.market_limit]}

    def _normalize_open_events(
        self,
        events: list[dict[str, Any]],
        previous_markets: dict[str, Market],
    ) -> dict[str, Market]:
        sports_events = [
            event for event in events if str(event.get("category", "")).lower() == "sports"
        ]
        candidate_events = sports_events or events
        flattened: list[tuple[dict[str, Any], dict[str, Any]]] = []
        for event in candidate_events:
            nested_markets = event.get("markets") or []
            for market in nested_markets:
                if str(market.get("status", "")).lower() not in {"open", "paused", "active"}:
                    continue
                flattened.append((event, market))
        normalized_markets: list[Market] = []
        for event, market in flattened:
            normalized_market = self._normalize_market(
                event,
                market,
                previous_markets.get(str(market.get("ticker"))),
            )
            normalized_markets.append(normalized_market)
        return self._rank_markets(normalized_markets)

    def _normalize_market(
        self,
        event: dict[str, Any],
        market: dict[str, Any],
        previous_market: Market | None,
    ) -> Market:
        ticker = str(market.get("ticker") or "")
        title = str(market.get("title") or event.get("title") or ticker)
        event_title = str(event.get("title") or "")
        market_subtitle = str(
            market.get("subtitle")
            or market.get("yes_sub_title")
            or market.get("sub_title")
            or ""
        )
        matchup = event_title or market_subtitle or title
        league = _league_from_text(
            str(event.get("series_ticker") or ""),
            event_title,
            market_subtitle,
            title,
        ) or str(event.get("series_ticker") or "Kalshi")
        sport = _sport_from_league(league, str(event.get("category") or "Sports"))

        bid_yes = _to_float(market.get("yes_bid_dollars"), 0.0)
        ask_yes = _to_float(market.get("yes_ask_dollars"), 0.0)
        last_yes = _to_float(market.get("last_price_dollars"), 0.0)
        if bid_yes <= 0 and ask_yes <= 0:
            mid_yes = clamp(last_yes or 0.5, 0.02, 0.98)
            bid_yes = clamp(mid_yes - 0.01, 0.01, 0.97)
            ask_yes = clamp(mid_yes + 0.01, bid_yes + 0.01, 0.99)
        elif bid_yes <= 0:
            ask_yes = clamp(ask_yes, 0.02, 0.99)
            bid_yes = clamp(ask_yes - 0.01, 0.01, 0.98)
        elif ask_yes <= 0:
            bid_yes = clamp(bid_yes, 0.01, 0.98)
            ask_yes = clamp(bid_yes + 0.01, bid_yes + 0.01, 0.99)
        mid_yes = clamp((bid_yes + ask_yes) / 2, 0.01, 0.99)
        last_yes = clamp(last_yes or mid_yes, 0.01, 0.99)
        previous_last = previous_market.last_yes if previous_market else mid_yes
        momentum = round((last_yes - previous_last) * 100, 2)
        model_shift = clamp((last_yes - previous_last) * 0.35, -0.03, 0.03)
        model_yes = clamp(mid_yes + model_shift, 0.01, 0.99)
        status = str(market.get("status") or "open").upper()
        close_time = str(market.get("close_time") or market.get("expiration_time") or "")
        volume = _to_int(market.get("volume_fp"))
        liquidity = _to_int(market.get("liquidity_dollars"))
        spread = ask_yes - bid_yes
        hours_to_close = _hours_until_close(close_time)
        resolution_bucket = _resolution_bucket(hours_to_close)
        priority_score = _market_priority_score(hours_to_close, volume, liquidity, spread)
        volatility = clamp(abs(last_yes - previous_last) + spread * 0.5, 0.005, 0.12)
        note_bits = [
            "Public Kalshi open market feed.",
            f"Event: {event_title}." if event_title else "",
            f"Outcome: {market_subtitle}." if market_subtitle else "",
            f"Resolution bucket: {resolution_bucket}." if resolution_bucket != "unknown" else "",
        ]
        normalized_status = "LIVE" if status in {"OPEN", "ACTIVE"} else status
        return Market(
            exchange=self.label,
            ticker=ticker,
            title=title,
            sport=sport,
            league=league,
            matchup=matchup,
            status=normalized_status,
            score=market_subtitle,
            clock=_format_close_label(close_time, status),
            venue=str(event.get("series_ticker") or "Kalshi"),
            fair_yes=mid_yes,
            model_yes=model_yes,
            bid_yes=bid_yes,
            ask_yes=ask_yes,
            last_yes=last_yes,
            volatility=volatility,
            liquidity=liquidity,
            volume=volume,
            edge_yes=model_yes - mid_yes,
            momentum=momentum,
            regime="Live public market",
            notes=" ".join(bit for bit in note_bits if bit).strip(),
            close_time=close_time,
            hours_to_close=hours_to_close,
            resolution_bucket=resolution_bucket,
            priority_score=priority_score,
            updated_at=str(market.get("updated_time") or now_iso()),
        )

    def status(self) -> dict:
        notes = []
        ws_snapshot = self.ws_client.snapshot()
        if self.using_fallback:
            notes.append(
                "Public Kalshi market sync is unavailable or still pending, so the workstation is showing the synthetic fallback slate."
            )
        elif self.last_sync_mode == "live_stale":
            notes.append(
                "The workstation is holding the last successful live Kalshi snapshot because the most recent refresh attempt failed."
            )
        else:
            notes.append(
                "Market discovery is polling current open Kalshi markets from the public REST API while execution stays paper-only."
            )
        if self.ws_enabled and self.ws_client.enabled:
            if ws_snapshot["connected"]:
                notes.append("Authenticated Kalshi ticker WebSocket is connected for near-real-time market updates.")
            elif ws_snapshot["lastError"]:
                notes.append(f"WebSocket status: {ws_snapshot['lastError']}")
            else:
                notes.append("Authenticated WebSocket is configured and waiting for a successful connection.")
        elif self.ws_enabled:
            notes.append("Add KALSHI_API_KEY_ID and KALSHI_PRIVATE_KEY_PATH to enable authenticated WebSocket ticker updates.")
        if self.last_sync_at:
            notes.append(f"Last successful sync: {self.last_sync_at}.")
        if self.last_sync_error:
            notes.append(f"Last sync error: {self.last_sync_error}")
        return {
            "key": self.key,
            "label": self.label,
            "role": "primary execution + market data",
            "executionEnabled": True,
            "dataEnabled": True,
            "normalized": True,
            "state": self.last_sync_mode,
            "notes": notes,
            "capabilities": [
                "orderbook",
                "paper_execution",
                "public_open_markets",
                "authenticated_ws_ticker" if self.ws_enabled else "rest_polling_only",
                "risk_hooks",
                "strategy_loop",
            ],
        }

    def close(self) -> None:
        self.ws_client.stop()


class SecondaryVenueScaffoldAdapter(VenueAdapter):
    key = "secondary_scaffold"
    label = "Second Venue Scaffold"

    def bootstrap_markets(self) -> dict[str, Market]:
        return {}

    def step(self, markets: dict[str, Market]) -> dict[str, Market]:
        return markets

    def status(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "role": "future scanner / hedge venue",
            "executionEnabled": False,
            "dataEnabled": False,
            "normalized": True,
            "state": "scaffold_only",
            "notes": [
                "Reserved for a second venue adapter once legal access and contract normalization are ready.",
                "Not part of MVP execution path; intended for future relative-value scans and hedge routing.",
            ],
            "capabilities": ["schema_ready", "arb_hooks", "future_data_ingest"],
        }
