from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from .models import Market


ARBITRAGE_VENUES = {"kalshi", "polymarket"}

ARBITRAGE_STOPWORDS = {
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


def _token_set(value: str) -> set[str]:
    tokens = []
    current = []
    for character in value.lower():
        if character.isalnum():
            current.append(character)
        elif current:
            token = "".join(current)
            if len(token) > 1 and token not in ARBITRAGE_STOPWORDS:
                tokens.append(token)
            current = []
    if current:
        token = "".join(current)
        if len(token) > 1 and token not in ARBITRAGE_STOPWORDS:
            tokens.append(token)
    return set(tokens)


class CrossVenueArbPlanner:
    def __init__(self) -> None:
        self.min_edge_cents = 1.0
        self.fee_buffer_cents = 0.8
        self.slippage_buffer_cents = 0.9
        self.fuzzy_match_threshold = 0.46

    def _readiness_score(self, markets: list[Market]) -> float:
        primary = max(markets, key=lambda market: (market.volume, market.liquidity))
        spread_cents = (primary.ask_yes - primary.bid_yes) * 100
        venues = {market.venue_key for market in markets}
        venue_score = 30.0 if ARBITRAGE_VENUES.issubset(venues) else 0.0
        volume_score = min(30.0, primary.volume / 2500)
        liquidity_score = min(20.0, primary.liquidity / 1000)
        spread_score = max(0.0, 20.0 - spread_cents)
        return round(venue_score + volume_score + liquidity_score + spread_score, 2)

    def _next_step(self, venues: list[str], readiness_score: float) -> str:
        if not ARBITRAGE_VENUES.issubset(set(venues)):
            return "Map this outcome across both Kalshi and Polymarket before routing."
        if readiness_score < 55:
            return "Mapped, but liquidity or spread quality is still too weak for routing."
        return "Mapped and liquid enough for fee, slippage, and fill-risk checks."

    def _market_tokens(self, market: Market) -> set[str]:
        return _token_set(
            " ".join(
                [
                    market.title,
                    market.matchup,
                    market.outcome,
                    market.score,
                    market.league,
                    market.sport,
                ]
            )
        )

    def _match_score(self, left: Market, right: Market) -> float:
        left_tokens = self._market_tokens(left)
        right_tokens = self._market_tokens(right)
        if not left_tokens or not right_tokens:
            return 0.0
        overlap = len(left_tokens & right_tokens)
        union = len(left_tokens | right_tokens)
        token_score = overlap / union if union else 0.0
        league_bonus = 0.12 if left.league and right.league and left.league.upper() == right.league.upper() else 0.0
        sport_bonus = 0.06 if left.sport and right.sport and left.sport.lower() == right.sport.lower() else 0.0
        outcome_bonus = 0.1 if _token_set(left.outcome or left.score) & _token_set(right.outcome or right.score) else 0.0
        return round(min(1.0, token_score + league_bonus + sport_bonus + outcome_bonus), 3)

    def _fuzzy_groups(self, markets: list[Market]) -> list[tuple[str, list[Market], float]]:
        kalshi_markets = [
            market
            for market in markets
            if market.venue_key == "kalshi" and market.volume > 0
        ]
        poly_markets = [
            market
            for market in markets
            if market.venue_key == "polymarket" and market.volume > 0
        ]
        fuzzy_groups = []
        used_poly_tickers: set[str] = set()
        for kalshi_market in sorted(kalshi_markets, key=lambda market: market.volume, reverse=True)[:160]:
            best_match: Market | None = None
            best_score = 0.0
            for poly_market in sorted(poly_markets, key=lambda market: market.volume, reverse=True)[:160]:
                if poly_market.ticker in used_poly_tickers:
                    continue
                if kalshi_market.canonical_id and kalshi_market.canonical_id == poly_market.canonical_id:
                    continue
                score = self._match_score(kalshi_market, poly_market)
                if score > best_score:
                    best_match = poly_market
                    best_score = score
            if best_match is not None and best_score >= self.fuzzy_match_threshold:
                used_poly_tickers.add(best_match.ticker)
                fuzzy_groups.append(
                    (
                        f"fuzzy::{kalshi_market.ticker}::{best_match.ticker}",
                        [kalshi_market, best_match],
                        best_score,
                    )
                )
        return fuzzy_groups

    def _scan_group(
        self,
        canonical_id: str,
        grouped_markets: list[Market],
        mapping_source: str,
        match_score: float | None = None,
    ) -> tuple[dict, dict | None, bool]:
        arb_markets = [market for market in grouped_markets if market.venue_key in ARBITRAGE_VENUES]
        scanned_markets = arb_markets or grouped_markets
        venues = sorted({market.venue_key for market in scanned_markets})
        primary = max(scanned_markets, key=lambda market: (market.volume, market.liquidity))
        best_bid = max(scanned_markets, key=lambda market: market.bid_yes)
        best_ask = min(scanned_markets, key=lambda market: market.ask_yes)
        readiness_score = self._readiness_score(scanned_markets)
        synthetic_edge = (best_bid.bid_yes - best_ask.ask_yes) * 100
        net_edge = synthetic_edge - self.fee_buffer_cents - self.slippage_buffer_cents
        mapped = ARBITRAGE_VENUES.issubset(set(venues))
        missing_venues = sorted(ARBITRAGE_VENUES - set(venues))
        opportunity = None
        if mapped and net_edge >= self.min_edge_cents:
            opportunity = {
                "canonicalId": canonical_id,
                "title": primary.matchup or primary.title,
                "buyVenue": best_ask.venue_key,
                "buyTicker": best_ask.ticker,
                "buyAsk": round(best_ask.ask_yes, 4),
                "sellVenue": best_bid.venue_key,
                "sellTicker": best_bid.ticker,
                "sellBid": round(best_bid.bid_yes, 4),
                "edgeCents": round(synthetic_edge, 2),
                "netEdgeCents": round(net_edge, 2),
                "feeBufferCents": self.fee_buffer_cents,
                "slippageBufferCents": self.slippage_buffer_cents,
                "mappingSource": mapping_source,
                "matchScore": match_score,
            }
        watchlist_item = {
            "canonicalId": canonical_id,
            "settlementKey": canonical_id.split("::")[0],
            "canonicalMarket": primary.matchup or primary.title,
            "normalizedOutcome": (primary.outcome or primary.score or primary.title).lower().strip(),
            "outcome": primary.outcome or primary.score or primary.title,
            "primaryTicker": primary.ticker,
            "primaryVenue": primary.venue_key,
            "secondaryTicker": f"pending_{missing_venues[0]}_mapping" if missing_venues else "mapped",
            "venues": venues,
            "venueLabels": sorted({market.exchange for market in scanned_markets}),
            "executionVenues": sorted(ARBITRAGE_VENUES),
            "referenceOnlyVenues": sorted({market.venue_key for market in grouped_markets if market.venue_key not in ARBITRAGE_VENUES}),
            "volume": primary.volume,
            "volume24h": primary.volume_24h,
            "readinessScore": readiness_score,
            "status": "awaiting_kalshi_polymarket_pair" if not mapped else "mapped",
            "spreadCents": round((primary.ask_yes - primary.bid_yes) * 100, 2),
            "bestBid": round(best_bid.bid_yes, 4),
            "bestBidVenue": best_bid.venue_key,
            "bestAsk": round(best_ask.ask_yes, 4),
            "bestAskVenue": best_ask.venue_key,
            "syntheticEdgeCents": round(synthetic_edge, 2),
            "netEdgeCents": round(net_edge, 2),
            "routingGate": "needs_kalshi_polymarket_pair" if not mapped else "fee_slippage_fill_check",
            "mappingSource": mapping_source,
            "matchScore": match_score,
            "nextStep": self._next_step(venues, readiness_score),
        }
        return watchlist_item, opportunity, mapped

    def snapshot(self, markets: Iterable[Market] = ()) -> dict:
        all_markets = list(markets)
        market_list = [market for market in all_markets if market.venue_key in ARBITRAGE_VENUES]
        canonical_groups: dict[str, list[Market]] = defaultdict(list)
        for market in market_list:
            canonical_groups[market.canonical_id or market.ticker].append(market)

        watchlist = []
        opportunities = []
        ready_pairs = 0
        for canonical_id, grouped_markets in canonical_groups.items():
            item, opportunity, mapped = self._scan_group(canonical_id, grouped_markets, "canonical_id")
            if mapped:
                ready_pairs += 1
            if opportunity:
                opportunities.append(opportunity)
            watchlist.append(item)

        exact_pair_keys = {
            tuple(sorted(market.ticker for market in grouped_markets))
            for grouped_markets in canonical_groups.values()
            if ARBITRAGE_VENUES.issubset({market.venue_key for market in grouped_markets})
        }
        for fuzzy_id, grouped_markets, match_score in self._fuzzy_groups(market_list):
            pair_key = tuple(sorted(market.ticker for market in grouped_markets))
            if pair_key in exact_pair_keys:
                continue
            item, opportunity, mapped = self._scan_group(fuzzy_id, grouped_markets, "fuzzy_text", match_score)
            if mapped:
                ready_pairs += 1
            if opportunity:
                opportunities.append(opportunity)
            watchlist.append(item)

        watchlist.sort(key=lambda item: (item["readinessScore"], item["volume"], item["volume24h"]), reverse=True)
        opportunities.sort(key=lambda item: item["netEdgeCents"], reverse=True)
        return {
            "enabled": False,
            "status": "Kalshi + Polymarket arb scanner",
            "executionMode": "kalshi_paper_polymarket_read_only",
            "executionBoundary": "kalshi_polymarket_only",
            "arbVenues": sorted(ARBITRAGE_VENUES),
            "referenceOnlyVenueCount": len([market for market in all_markets if market.venue_key not in ARBITRAGE_VENUES]),
            "trackedPairs": len(watchlist),
            "readyPairs": ready_pairs,
            "opportunities": opportunities[:8],
            "notes": [
                "Only Kalshi and Polymarket markets are eligible for arb pairing and duplicate-market routing.",
                "Polymarket is wired in as a read-only market data venue; trading remains paper-only.",
                "Sportsbook and other external odds feeds are reference-only inputs for fair value and confidence.",
                "Exact canonical matches are preferred, with conservative fuzzy matching for similarly worded Kalshi and Polymarket contracts.",
                "Opportunity scoring compares best bid versus best ask across venues, then subtracts fee and slippage buffers before surfacing an edge.",
            ],
            "watchlist": watchlist[:12],
        }
