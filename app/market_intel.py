from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import Market, clamp, now_iso


ARBITRAGE_VENUES = {"kalshi", "polymarket"}


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _age_seconds(value: str | None) -> float | None:
    parsed = _parse_iso(value)
    if parsed is None:
        return None
    return max(0.0, (datetime.now(timezone.utc) - parsed).total_seconds())


def _normalized_key(value: str) -> str:
    return " ".join("".join(character.lower() if character.isalnum() else " " for character in value).split())


def _tokens(value: str) -> set[str]:
    stopwords = {
        "a",
        "an",
        "and",
        "at",
        "be",
        "before",
        "by",
        "for",
        "game",
        "in",
        "of",
        "on",
        "or",
        "the",
        "to",
        "vs",
        "will",
        "win",
        "winner",
        "yes",
        "no",
    }
    return {token for token in _normalized_key(value).split() if len(token) > 1 and token not in stopwords}


def _text_similarity(left: str, right: str) -> float:
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    overlap = len(left_tokens & right_tokens)
    union = len(left_tokens | right_tokens)
    return overlap / union if union else 0.0


@dataclass
class ExternalConsensusPoint:
    key: str
    label: str
    probability: float
    source: str
    updated_at: str
    confidence: float = 0.58

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "probability": round(self.probability, 4),
            "probabilityPct": round(self.probability * 100, 2),
            "source": self.source,
            "updatedAt": self.updated_at,
            "confidence": round(self.confidence, 2),
        }


class SportsbookConsensusAdapter:
    key = "sportsbook_consensus"
    label = "Sportsbook Consensus"

    def __init__(self) -> None:
        self.enabled = os.getenv("ODDS_CONSENSUS_ENABLE", "false").lower() in {"1", "true", "yes"}
        self.refresh_seconds = max(15, int(os.getenv("ODDS_CONSENSUS_REFRESH_SECONDS", "45")))
        self.static_file = os.getenv("ODDS_CONSENSUS_STATIC_FILE", "").strip()
        self.the_odds_api_key = os.getenv("THEODDSAPI_API_KEY", "").strip()
        self.the_odds_api_base_url = os.getenv("THEODDSAPI_BASE_URL", "https://api.the-odds-api.com").rstrip("/")
        self.the_odds_api_sports = [
            item.strip()
            for item in os.getenv(
                "THEODDSAPI_SPORT_KEYS",
                "basketball_nba,icehockey_nhl,baseball_mlb,americanfootball_nfl",
            ).split(",")
            if item.strip()
        ]
        self.opticodds_api_key = os.getenv("OPTICODDS_API_KEY", "").strip()
        self.opticodds_endpoint = os.getenv("OPTICODDS_ODDS_URL", "").strip()
        self.last_refresh_monotonic = 0.0
        self.last_sync_at = ""
        self.last_error = ""
        self.points: list[ExternalConsensusPoint] = []

    def step(self) -> list[ExternalConsensusPoint]:
        current = time.monotonic()
        if self.last_refresh_monotonic and current - self.last_refresh_monotonic < self.refresh_seconds:
            return self.points
        self.last_refresh_monotonic = current
        next_points: list[ExternalConsensusPoint] = []
        try:
            next_points.extend(self._load_static_points())
            if self.enabled and self.the_odds_api_key:
                next_points.extend(self._fetch_the_odds_api_points())
            if self.enabled and self.opticodds_api_key and self.opticodds_endpoint:
                next_points.extend(self._fetch_configured_opticodds_points())
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = str(exc)
            return self.points
        self.points = next_points
        self.last_sync_at = now_iso() if next_points else self.last_sync_at
        self.last_error = ""
        return self.points

    def _load_static_points(self) -> list[ExternalConsensusPoint]:
        if not self.static_file:
            return []
        path = Path(self.static_file).expanduser()
        if not path.exists():
            raise OSError(f"ODDS_CONSENSUS_STATIC_FILE not found: {self.static_file}")
        payload = json.loads(path.read_text())
        rows = payload.get("markets", payload) if isinstance(payload, dict) else payload
        points = []
        for row in rows or []:
            probability = self._probability_from_row(row)
            key = str(row.get("canonicalId") or row.get("ticker") or row.get("matchup") or row.get("key") or "")
            if not key or probability is None:
                continue
            points.append(
                ExternalConsensusPoint(
                    key=_normalized_key(key),
                    label=str(row.get("label") or row.get("title") or key),
                    probability=probability,
                    source=str(row.get("source") or "static_consensus"),
                    updated_at=str(row.get("updatedAt") or now_iso()),
                    confidence=clamp(float(row.get("confidence", 0.62)), 0.1, 0.95),
                )
            )
        return points

    def _fetch_the_odds_api_points(self) -> list[ExternalConsensusPoint]:
        points: list[ExternalConsensusPoint] = []
        for sport_key in self.the_odds_api_sports[:8]:
            params = {
                "apiKey": self.the_odds_api_key,
                "regions": os.getenv("THEODDSAPI_REGIONS", "us"),
                "markets": "h2h",
                "oddsFormat": "decimal",
            }
            url = f"{self.the_odds_api_base_url}/v4/sports/{sport_key}/odds?{urlencode(params)}"
            request = Request(url, headers={"Accept": "application/json", "User-Agent": "KalshiScalpxr/0.1"})
            with urlopen(request, timeout=8) as response:
                games = json.loads(response.read().decode("utf-8"))
            for game in games if isinstance(games, list) else []:
                points.extend(self._points_from_the_odds_api_game(game, sport_key))
        return points

    def _points_from_the_odds_api_game(self, game: dict[str, Any], sport_key: str) -> list[ExternalConsensusPoint]:
        home = str(game.get("home_team") or "")
        away = str(game.get("away_team") or "")
        matchup = f"{away} vs {home}".strip()
        if not home or not away:
            return []
        prices_by_team: dict[str, list[float]] = {home: [], away: []}
        for bookmaker in game.get("bookmakers") or []:
            for market in bookmaker.get("markets") or []:
                if market.get("key") != "h2h":
                    continue
                for outcome in market.get("outcomes") or []:
                    name = str(outcome.get("name") or "")
                    price = float(outcome.get("price") or 0)
                    if name in prices_by_team and price > 1:
                        prices_by_team[name].append(1 / price)
        if not prices_by_team[home] or not prices_by_team[away]:
            return []
        home_raw = sum(prices_by_team[home]) / len(prices_by_team[home])
        away_raw = sum(prices_by_team[away]) / len(prices_by_team[away])
        hold = max(0.01, home_raw + away_raw)
        now = str(game.get("commence_time") or now_iso())
        confidence = clamp(0.52 + min(0.24, (len(prices_by_team[home]) + len(prices_by_team[away])) / 40), 0.45, 0.82)
        return [
            ExternalConsensusPoint(
                key=_normalized_key(f"{matchup} {home} {sport_key}"),
                label=f"{matchup}: {home}",
                probability=clamp(home_raw / hold, 0.01, 0.99),
                source="the_odds_api",
                updated_at=now,
                confidence=confidence,
            ),
            ExternalConsensusPoint(
                key=_normalized_key(f"{matchup} {away} {sport_key}"),
                label=f"{matchup}: {away}",
                probability=clamp(away_raw / hold, 0.01, 0.99),
                source="the_odds_api",
                updated_at=now,
                confidence=confidence,
            ),
        ]

    def _fetch_configured_opticodds_points(self) -> list[ExternalConsensusPoint]:
        request = Request(
            self.opticodds_endpoint,
            headers={
                "Accept": "application/json",
                "User-Agent": "KalshiScalpxr/0.1",
                "X-Api-Key": self.opticodds_api_key,
            },
        )
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        rows = payload.get("data", payload.get("odds", payload)) if isinstance(payload, dict) else payload
        points = []
        for row in rows if isinstance(rows, list) else []:
            probability = self._probability_from_row(row)
            label = str(row.get("label") or row.get("name") or row.get("team") or row.get("market") or "")
            key = str(row.get("canonicalId") or row.get("event") or row.get("game") or label)
            if not key or probability is None:
                continue
            points.append(
                ExternalConsensusPoint(
                    key=_normalized_key(f"{key} {label}"),
                    label=label or key,
                    probability=probability,
                    source="opticodds_configured",
                    updated_at=str(row.get("updatedAt") or row.get("last_update") or now_iso()),
                    confidence=0.62,
                )
            )
        return points

    def _probability_from_row(self, row: dict[str, Any]) -> float | None:
        for key in ("probability", "probabilityYes", "fairYes", "modelYes", "impliedProbability"):
            if key in row:
                return clamp(float(row[key]), 0.01, 0.99)
        american = row.get("americanOdds") or row.get("oddsAmerican")
        if american not in (None, ""):
            odds = float(american)
            if odds < 0:
                return clamp(abs(odds) / (abs(odds) + 100), 0.01, 0.99)
            return clamp(100 / (odds + 100), 0.01, 0.99)
        decimal = row.get("decimalOdds") or row.get("oddsDecimal")
        if decimal not in (None, "") and float(decimal) > 1:
            return clamp(1 / float(decimal), 0.01, 0.99)
        return None

    def status(self) -> dict:
        notes = []
        if self.static_file:
            notes.append(f"Static consensus file configured: {self.static_file}.")
        if self.enabled and self.the_odds_api_key:
            notes.append("TheOddsAPI polling is configured for moneyline consensus.")
        elif self.enabled:
            notes.append("Set THEODDSAPI_API_KEY to add sportsbook moneyline consensus.")
        if self.enabled and self.opticodds_api_key and self.opticodds_endpoint:
            notes.append("OpticOdds-compatible configured endpoint is active.")
        else:
            notes.append("Set OPTICODDS_API_KEY and OPTICODDS_ODDS_URL to add a configured OpticOdds feed.")
        if not self.enabled and not self.static_file:
            notes.append("External odds consensus is off; internal venue consensus still runs from Kalshi/Polymarket prices.")
        if self.last_sync_at:
            notes.append(f"Last consensus sync: {self.last_sync_at}.")
        if self.last_error:
            notes.append(f"Last consensus error: {self.last_error}")
        return {
            "key": self.key,
            "label": self.label,
            "enabled": self.enabled or bool(self.static_file),
            "state": "live" if self.points else "internal_only",
            "pointCount": len(self.points),
            "lastSyncAt": self.last_sync_at,
            "lastError": self.last_error,
            "capabilities": ["moneyline_consensus", "static_consensus_file", "venue_blend_input"],
            "notes": notes,
        }


class OrderbookDepthModel:
    def snapshot(self, market: Market) -> dict:
        spread_cents = max(0.1, (market.ask_yes - market.bid_yes) * 100)
        volume_scale = math.log1p(max(0, market.volume))
        liquidity_scale = math.log1p(max(0, market.liquidity))
        base_size = max(1, int(round((volume_scale * 0.9 + liquidity_scale * 1.6) / max(0.55, spread_cents / 5))))
        bid_levels = []
        ask_levels = []
        for level in range(5):
            offset = (level * max(0.005, spread_cents / 400)) + 0.005
            bid_price = clamp(market.bid_yes - offset, 0.01, 0.98)
            ask_price = clamp(market.ask_yes + offset, bid_price + 0.01, 0.99)
            size_multiplier = 1 + level * 0.55
            bid_levels.append({"price": round(bid_price, 4), "contracts": int(max(1, base_size * size_multiplier))})
            ask_levels.append({"price": round(ask_price, 4), "contracts": int(max(1, base_size * (size_multiplier + 0.25)))})
        depth_score = clamp(
            18
            + min(32, volume_scale * 4.2)
            + min(24, liquidity_scale * 3.6)
            + max(0, 26 - spread_cents * 3.1),
            0,
            100,
        )
        five_lot_slippage = self._estimate_slippage_cents(ask_levels, market.ask_yes, 5)
        one_lot_slippage = self._estimate_slippage_cents(ask_levels, market.ask_yes, 1)
        quality = "deep" if depth_score >= 76 else "usable" if depth_score >= 50 else "thin"
        return {
            "source": "estimated_book",
            "quality": quality,
            "depthScore": round(depth_score, 1),
            "bidLevels": bid_levels,
            "askLevels": ask_levels,
            "bestBidSize": bid_levels[0]["contracts"],
            "bestAskSize": ask_levels[0]["contracts"],
            "estimatedOneLotSlippageCents": one_lot_slippage,
            "estimatedFiveLotSlippageCents": five_lot_slippage,
            "note": "Estimated depth until native Kalshi/Polymarket order-book endpoints are connected.",
        }

    def _estimate_slippage_cents(self, levels: list[dict], reference_price: float, quantity: int) -> float:
        remaining = max(1, quantity)
        total_cost = 0.0
        filled = 0
        for level in levels:
            take = min(remaining, int(level["contracts"]))
            if take <= 0:
                continue
            total_cost += take * float(level["price"])
            filled += take
            remaining -= take
            if remaining <= 0:
                break
        if filled <= 0:
            return 0.0
        avg_price = total_cost / filled
        return round(max(0.0, (avg_price - reference_price) * 100), 2)


class MarketIntelligenceHub:
    def __init__(self) -> None:
        self.consensus_adapter = SportsbookConsensusAdapter()
        self.depth_model = OrderbookDepthModel()
        self.groups: dict[str, list[Market]] = {}
        self.market_list: list[Market] = []
        self.external_points: list[ExternalConsensusPoint] = []
        self.adapter_statuses: list[dict] = []
        self.last_step_at = ""

    def step(self, markets: Iterable[Market], adapter_statuses: list[dict] | None = None) -> None:
        market_list = list(markets)
        self.market_list = market_list
        groups: dict[str, list[Market]] = {}
        for market in market_list:
            for key in self._market_keys(market):
                groups.setdefault(key, []).append(market)
        self.groups = groups
        self.adapter_statuses = adapter_statuses or self.adapter_statuses
        self.external_points = self.consensus_adapter.step()
        self.last_step_at = now_iso()

    def consensus_for(self, market: Market) -> dict:
        market_mid = (market.bid_yes + market.ask_yes) / 2
        group = self._best_group_for(market)
        arb_group = [peer for peer in group if peer.venue_key in ARBITRAGE_VENUES]
        reference_group = [peer for peer in group if peer.venue_key not in ARBITRAGE_VENUES]
        venue_points = []
        for peer in arb_group:
            midpoint = (peer.bid_yes + peer.ask_yes) / 2
            weight = 1.0 + min(4.0, math.log1p(max(0, peer.volume)) / 3) + min(2.5, math.log1p(max(0, peer.liquidity)) / 5)
            if peer.venue_key != market.venue_key:
                weight += 1.25
            venue_points.append(
                {
                    "source": peer.venue_key,
                    "label": peer.exchange,
                    "ticker": peer.ticker,
                    "probability": midpoint,
                    "probabilityPct": round(midpoint * 100, 2),
                    "weight": round(weight, 2),
                    "updatedAt": peer.updated_at,
                }
            )
        reference_points = []
        for peer in reference_group:
            midpoint = (peer.bid_yes + peer.ask_yes) / 2
            reference_points.append(
                {
                    "source": peer.venue_key,
                    "label": peer.exchange,
                    "ticker": peer.ticker,
                    "probability": midpoint,
                    "probabilityPct": round(midpoint * 100, 2),
                    "weight": round(0.8 + min(1.8, math.log1p(max(0, peer.volume)) / 4), 2),
                    "updatedAt": peer.updated_at,
                    "role": "reference_only",
                }
            )
        external = self._matching_external_points(market)
        weighted_values = [(point["probability"], point["weight"]) for point in venue_points]
        weighted_values.extend((point["probability"], point["weight"]) for point in reference_points)
        weighted_values.extend((point.probability, 2.6 * point.confidence) for point in external)
        if not weighted_values:
            fair_probability = market_mid
        else:
            total_weight = sum(weight for _, weight in weighted_values)
            fair_probability = sum(probability * weight for probability, weight in weighted_values) / total_weight
        values = [point["probability"] for point in venue_points + reference_points] + [point.probability for point in external]
        dispersion = max(values) - min(values) if len(values) > 1 else 0.0
        venues = sorted({peer.venue_key for peer in arb_group})
        reference_venues = sorted({peer.venue_key for peer in reference_group} | {point.source for point in external})
        has_cross_venue = ARBITRAGE_VENUES.issubset(set(venues))
        reference_count = len(reference_points) + len(external)
        confidence = clamp(
            0.28
            + min(0.26, len(venue_points) * 0.07)
            + (0.18 if has_cross_venue else 0.0)
            + min(0.18, reference_count * 0.06)
            + max(0.0, 0.16 - dispersion * 1.8),
            0.12,
            0.9,
        )
        return {
            "source": "reference+venue_stack" if reference_count else "venue_stack",
            "fairProbability": round(clamp(fair_probability, 0.01, 0.99), 4),
            "fairProbabilityPct": round(clamp(fair_probability, 0.01, 0.99) * 100, 2),
            "marketMidProbabilityPct": round(market_mid * 100, 2),
            "edgeToConsensusCents": round((fair_probability - market_mid) * 100, 2),
            "dispersionCents": round(dispersion * 100, 2),
            "confidence": round(confidence, 2),
            "hasCrossVenue": has_cross_venue,
            "venues": venues,
            "venueCount": len(venues),
            "arbVenueCount": len(venues),
            "referenceVenues": reference_venues,
            "referenceCount": reference_count,
            "sourceCount": len(venue_points) + reference_count,
            "venuePoints": venue_points[:6],
            "referencePoints": reference_points[:6],
            "externalPoints": [point.to_dict() for point in external[:6]],
            "executionBoundary": "kalshi_polymarket_only",
            "updatedAt": self.last_step_at or now_iso(),
        }

    def depth_for(self, market: Market) -> dict:
        return self.depth_model.snapshot(market)

    def venue_comparison_for(self, market: Market) -> dict:
        group = self._best_group_for(market)
        comparison_group = [peer for peer in group if peer.venue_key in ARBITRAGE_VENUES]
        if market.venue_key in ARBITRAGE_VENUES and all(peer.ticker != market.ticker for peer in comparison_group):
            comparison_group.append(market)
        venues = sorted({peer.venue_key for peer in comparison_group})
        reference_venues = sorted({peer.venue_key for peer in group if peer.venue_key not in ARBITRAGE_VENUES})
        rows = []
        for peer in sorted(comparison_group, key=lambda item: (item.venue_key != "kalshi", item.venue_key, item.ticker)):
            mid_yes = (peer.bid_yes + peer.ask_yes) / 2
            rows.append(
                {
                    "ticker": peer.ticker,
                    "venueKey": peer.venue_key,
                    "venueLabel": peer.exchange,
                    "title": peer.title,
                    "outcome": peer.outcome or peer.score,
                    "bidYes": round(peer.bid_yes, 4),
                    "askYes": round(peer.ask_yes, 4),
                    "midYes": round(mid_yes, 4),
                    "bidNo": round(1 - peer.ask_yes, 4),
                    "askNo": round(1 - peer.bid_yes, 4),
                    "spreadCents": round((peer.ask_yes - peer.bid_yes) * 100, 2),
                    "volume": peer.volume,
                    "volume24h": peer.volume_24h,
                    "liquidity": peer.liquidity,
                    "hoursToClose": None if peer.hours_to_close is None else round(peer.hours_to_close, 2),
                    "resolutionBucket": peer.resolution_bucket,
                    "updatedAt": peer.updated_at,
                    "isCurrent": peer.ticker == market.ticker,
                }
            )
        best_yes_ask = min(rows, key=lambda item: item["askYes"]) if rows else None
        best_yes_bid = max(rows, key=lambda item: item["bidYes"]) if rows else None
        cross_edge = 0.0
        if best_yes_ask and best_yes_bid:
            cross_edge = (float(best_yes_bid["bidYes"]) - float(best_yes_ask["askYes"])) * 100
        return {
            "eventKey": market.arb_group or market.canonical_id or market.ticker,
            "eventLabel": market.matchup or market.title,
            "mappingSource": self._comparison_mapping_source(market, comparison_group),
            "hasCrossVenue": ARBITRAGE_VENUES.issubset(set(venues)),
            "venueCount": len(venues),
            "venues": venues,
            "executionBoundary": "kalshi_polymarket_only",
            "referenceVenues": reference_venues,
            "referenceVenueCount": len(reference_venues),
            "currentVenue": market.venue_key,
            "rows": rows,
            "bestYesAsk": best_yes_ask,
            "bestYesBid": best_yes_bid,
            "crossVenueEdgeCents": round(cross_edge, 2),
        }

    def source_stack_for(self, market: Market, live_game: dict | None, consensus: dict, depth: dict) -> dict:
        age = _age_seconds(market.updated_at)
        freshness_score = self._freshness_score(age)
        venue_state = "live" if market.status == "LIVE" and freshness_score >= 0.45 else "stale"
        sources = [
            {
                "key": "venue_feed",
                "label": market.exchange,
                "state": venue_state,
                "confidence": round(freshness_score, 2),
                "detail": f"{market.venue_key} quote age {self._age_label(age)}",
                "updatedAt": market.updated_at,
            },
            {
                "key": "cross_venue_map",
                "label": "Kalshi + Polymarket Map",
                "state": "mapped" if consensus.get("hasCrossVenue") else "single venue",
                "confidence": 0.78 if consensus.get("hasCrossVenue") else 0.36,
                "detail": f"{consensus.get('arbVenueCount', consensus.get('venueCount', 0))}/2 arb venues, {consensus.get('referenceCount', 0)} reference source(s)",
                "updatedAt": consensus.get("updatedAt", ""),
            },
            {
                "key": "consensus",
                "label": "Consensus Fair",
                "state": consensus.get("source", "venue_stack"),
                "confidence": consensus.get("confidence", 0.0),
                "detail": f"{consensus.get('fairProbabilityPct', 0):.1f}% fair, {consensus.get('dispersionCents', 0):.1f}c dispersion",
                "updatedAt": consensus.get("updatedAt", ""),
            },
            {
                "key": "depth",
                "label": "Book Depth",
                "state": depth.get("quality", "estimated"),
                "confidence": round(float(depth.get("depthScore", 0)) / 100, 2),
                "detail": f"5-lot slippage est. {depth.get('estimatedFiveLotSlippageCents', 0):.1f}c",
                "updatedAt": market.updated_at,
            },
        ]
        if live_game:
            sources.insert(
                2,
                {
                    "key": "live_game",
                    "label": str(live_game.get("provider") or "Live Game"),
                    "state": str(live_game.get("status") or "matched").lower(),
                    "confidence": live_game.get("sourceConfidence", 0.0),
                    "detail": f"{live_game.get('awayTeam', '')} {live_game.get('awayScore', '')} at {live_game.get('homeTeam', '')} {live_game.get('homeScore', '')}",
                    "updatedAt": str(live_game.get("updatedAt") or ""),
                },
            )
        if int(consensus.get("referenceCount", 0)) > 0:
            sources.insert(
                2,
                {
                    "key": "reference_odds",
                    "label": "Reference Odds",
                    "state": "model input only",
                    "confidence": min(0.72, 0.34 + int(consensus.get("referenceCount", 0)) * 0.08),
                    "detail": "Sportsbook/other feeds help fair value; they do not route arb orders.",
                    "updatedAt": consensus.get("updatedAt", ""),
                },
            )
        quality_score = round(sum(float(item.get("confidence", 0)) for item in sources) / max(1, len(sources)), 2)
        if quality_score >= 0.68:
            label = "strong"
        elif quality_score >= 0.48:
            label = "usable"
        else:
            label = "thin"
        return {
            "qualityLabel": label,
            "qualityScore": quality_score,
            "sources": sources,
            "stale": any(item["state"] == "stale" for item in sources),
        }

    def why_signal_for(self, market: Market, quant: dict, fill_risk: dict, depth: dict, consensus: dict) -> dict:
        edge = float(quant.get("probabilityGapCents", 0.0))
        spread = float(quant.get("spreadCents", 0.0))
        capture = float(quant.get("captureCents", 0.0))
        required = float(quant.get("requiredScalpEdgeCents", 0.0))
        consensus_edge = float(consensus.get("edgeToConsensusCents", 0.0))
        side = "YES" if edge >= 0 else "NO"
        if abs(edge) >= max(3.0, required * 0.65) and capture >= 2.0 and spread <= 8:
            headline = f"{side} setup is tradeable on paper"
            action = f"Buy {side}"
            tone = "ready"
        elif abs(edge) >= 2.0 or abs(consensus_edge) >= 2.0:
            headline = "Worth watching next refresh"
            action = "Watch"
            tone = "watch"
        else:
            headline = "No clean edge yet"
            action = "Wait"
            tone = "quiet"
        bullets = [
            f"Model {quant.get('modelProbabilityPct', 0):.1f}% vs market {quant.get('eventProbabilityPct', 0):.1f}% ({edge:+.1f}c).",
            f"Consensus fair {consensus.get('fairProbabilityPct', 0):.1f}% with {consensus.get('arbVenueCount', consensus.get('venueCount', 0))}/2 arb venues and {consensus.get('referenceCount', 0)} reference source(s).",
            f"Spread {spread:.1f}c, depth {depth.get('quality', 'estimated')}, fill risk {fill_risk.get('label', 'unknown')}.",
        ]
        blockers = []
        if spread > 8:
            blockers.append(f"Spread is wide at {spread:.1f}c.")
        if abs(edge) < 3:
            blockers.append("Model edge is under the 3c beginner threshold.")
        if capture < 2:
            blockers.append(f"Capture is only {capture:+.1f}c after buffers.")
        if not consensus.get("hasCrossVenue"):
            blockers.append("Only one Kalshi/Polymarket arb venue is mapped for this outcome.")
        return {
            "headline": headline,
            "tone": tone,
            "action": action,
            "side": side.lower(),
            "bullets": bullets,
            "blockers": blockers[:4],
            "modelBreakdown": [
                {"label": "Base model", "value": f"{quant.get('baseModelProbabilityPct', 0):.1f}%"},
                {"label": "Consensus", "value": f"{consensus.get('fairProbabilityPct', 0):.1f}%"},
                {
                    "label": "Live game",
                    "value": "--" if quant.get("liveGameProbabilityPct") is None else f"{quant.get('liveGameProbabilityPct'):.1f}%",
                },
            ],
        }

    def status(self) -> dict:
        group_count = len(self.groups)
        mapped_groups = len(
            [
                group
                for group in self._unique_groups()
                if self._has_arb_pair(group)
            ]
        )
        return {
            "status": "ready",
            "lastStepAt": self.last_step_at,
            "groupCount": group_count,
            "mappedGroups": mapped_groups,
            "arbVenues": sorted(ARBITRAGE_VENUES),
            "executionBoundary": "kalshi_polymarket_only",
            "externalConsensus": self.consensus_adapter.status(),
            "adapterStates": [
                {
                    "key": item.get("key"),
                    "label": item.get("label"),
                    "state": item.get("state"),
                    "dataEnabled": item.get("dataEnabled"),
                    "executionEnabled": item.get("executionEnabled"),
                }
                for item in self.adapter_statuses
            ],
        }

    def _market_keys(self, market: Market) -> list[str]:
        keys = []
        for value in (market.canonical_id, market.arb_group, market.matchup, market.title):
            normalized = _normalized_key(value or "")
            if normalized and normalized not in keys:
                keys.append(normalized)
        return keys or [market.ticker]

    def _best_group_for(self, market: Market) -> list[Market]:
        candidates = []
        for key in self._market_keys(market):
            group = self.groups.get(key) or []
            if group:
                candidates.append(group)
        if not candidates:
            exact_group = [market]
        else:
            exact_group = max(
                candidates,
                key=lambda group: (
                    len({item.venue_key for item in group if item.venue_key in ARBITRAGE_VENUES}),
                    len(group),
                    sum(item.volume for item in group),
                ),
            )
        if self._has_arb_pair(exact_group):
            return exact_group
        fuzzy_peer = self._best_fuzzy_peer(market)
        if fuzzy_peer is None:
            return exact_group
        fuzzy_group = [*exact_group]
        if all(peer.ticker != fuzzy_peer.ticker for peer in fuzzy_group):
            fuzzy_group.append(fuzzy_peer)
        return fuzzy_group

    def _comparison_mapping_source(self, market: Market, group: list[Market]) -> str:
        if not self._has_arb_pair(group):
            return "single_venue"
        for key in self._market_keys(market):
            exact_group = self.groups.get(key) or []
            if self._has_arb_pair(exact_group):
                return "canonical_or_event_key"
        return "fuzzy_event_match"

    def _best_fuzzy_peer(self, market: Market) -> Market | None:
        if market.venue_key not in ARBITRAGE_VENUES:
            return None
        best_peer = None
        best_score = 0.0
        for peer in self.market_list:
            if peer.ticker == market.ticker or peer.venue_key == market.venue_key:
                continue
            if peer.venue_key not in ARBITRAGE_VENUES:
                continue
            score = self._market_match_score(market, peer)
            if score > best_score:
                best_peer = peer
                best_score = score
        if best_score >= 0.52:
            return best_peer
        return None

    def _has_arb_pair(self, group: list[Market]) -> bool:
        return ARBITRAGE_VENUES.issubset({market.venue_key for market in group})

    def _market_match_score(self, left: Market, right: Market) -> float:
        left_text = " ".join([left.title, left.matchup, left.outcome, left.league, left.sport])
        right_text = " ".join([right.title, right.matchup, right.outcome, right.league, right.sport])
        score = _text_similarity(left_text, right_text)
        if left.league and right.league and left.league.upper() == right.league.upper():
            score += 0.12
        if left.sport and right.sport and left.sport.lower() == right.sport.lower():
            score += 0.06
        if _tokens(left.outcome or left.title) & _tokens(right.outcome or right.title):
            score += 0.08
        return min(1.0, score)

    def _matching_external_points(self, market: Market) -> list[ExternalConsensusPoint]:
        market_text = " ".join([market.canonical_id, market.ticker, market.matchup, market.title, market.outcome])
        matches = []
        for point in self.external_points:
            score = max(
                _text_similarity(market_text, point.key),
                _text_similarity(market_text, point.label),
            )
            if score >= 0.28:
                matches.append((score, point))
        matches.sort(key=lambda item: item[0], reverse=True)
        return [point for _, point in matches[:5]]

    def _freshness_score(self, age: float | None) -> float:
        if age is None:
            return 0.42
        if age <= 20:
            return 0.92
        if age <= 90:
            return 0.76
        if age <= 300:
            return 0.58
        if age <= 900:
            return 0.38
        return 0.18

    def _age_label(self, age: float | None) -> str:
        if age is None:
            return "unknown"
        if age < 60:
            return f"{age:.0f}s"
        return f"{age / 60:.1f}m"

    def _unique_groups(self) -> list[list[Market]]:
        seen: set[tuple[str, ...]] = set()
        unique = []
        for group in self.groups.values():
            key = tuple(sorted(market.ticker for market in group))
            if key in seen:
                continue
            seen.add(key)
            unique.append(group)
        return unique
