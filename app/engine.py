from __future__ import annotations

import math
import threading
from collections import deque
from datetime import datetime, timezone

from .adapters import KalshiPaperAdapter, PolymarketGammaAdapter, SecondaryVenueScaffoldAdapter
from .arb import CrossVenueArbPlanner
from .live_games import LiveGameHub, LiveScalpModel
from .market_intel import MarketIntelligenceHub
from .models import (
    ActivityLog,
    Fill,
    Market,
    Mode,
    Order,
    Position,
    RiskSettings,
    StrategyConfig,
    clamp,
    now_iso,
)
from .quant import build_probability_model


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def yes_equivalent(side: str, action: str, price: float, quantity: int) -> tuple[int, float]:
    if side == "yes":
        signed_qty = quantity if action == "buy" else -quantity
        return signed_qty, price
    signed_qty = -quantity if action == "buy" else quantity
    return signed_qty, 1 - price


class TradingEngine:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.mode: Mode = "paper"
        self.execution_venue_key = "kalshi_primary"
        self.paper_balance = 2500.0
        self.strategy = StrategyConfig()
        self.risk = RiskSettings()
        self.kalshi_adapter = KalshiPaperAdapter(seed=26)
        self.polymarket_adapter = PolymarketGammaAdapter(seed=42)
        self.secondary_adapter = SecondaryVenueScaffoldAdapter()
        self.arb_planner = CrossVenueArbPlanner()
        self.quant_model = build_probability_model()
        self.live_games = LiveGameHub()
        self.live_scalp_model = LiveScalpModel()
        self.market_intel = MarketIntelligenceHub()
        self.markets = self._bootstrap_market_adapters()
        self.live_games.step(self.markets.values())
        self._sync_market_intelligence_locked()
        self.price_history: dict[str, deque[dict]] = {}
        self.positions = {
            ticker: Position(ticker=ticker, title=market.title) for ticker, market in self.markets.items()
        }
        self._align_focus_ticker()
        self.orders: list[Order] = []
        self.fills: list[Fill] = []
        self.logs: list[ActivityLog] = []
        self.last_strategy_action: dict[str, float] = {}
        self.operator_notes = [
            "Execution is Kalshi-first by design: one venue to trade, one venue schema to normalize against.",
            "Polymarket is connected as the only read-only arb comparison venue.",
            "Sportsbooks and other odds APIs are reference-only inputs for fair value and confidence, not executable arb venues.",
            "Arb logic does not assume dual fills; every cross-venue edge still needs fee, slippage, liquidity, and legal routing checks before real execution.",
        ]
        self._record_market_history()
        self._log("info", "KalshiScalpxr initialized in paper mode.", "startup")

    def tick(self) -> dict:
        with self._lock:
            next_markets = self._step_market_adapters()
            self._reconcile_markets(next_markets)
            self.live_games.step(self.markets.values())
            self._sync_market_intelligence_locked()
            self._run_strategy()
            self._try_fill_resting_orders()
            self._record_market_history()
            return self._snapshot_locked()

    def snapshot(self) -> dict:
        with self._lock:
            return self._snapshot_locked()

    def shutdown(self) -> None:
        self.kalshi_adapter.close()
        self.polymarket_adapter.close()

    def _markets_for_venue(self, venue_key: str) -> dict[str, Market]:
        return {
            ticker: market
            for ticker, market in self.markets.items()
            if market.venue_key == venue_key
        }

    def _combine_market_maps(self, *market_maps: dict[str, Market]) -> dict[str, Market]:
        combined: dict[str, Market] = {}
        for market_map in market_maps:
            combined.update(market_map)
        return combined

    def _bootstrap_market_adapters(self) -> dict[str, Market]:
        return self._combine_market_maps(
            self.kalshi_adapter.bootstrap_markets(),
            self.polymarket_adapter.bootstrap_markets(),
        )

    def _step_market_adapters(self) -> dict[str, Market]:
        kalshi_markets = self.kalshi_adapter.step(self._markets_for_venue("kalshi"))
        polymarket_markets = self.polymarket_adapter.step(self._markets_for_venue("polymarket"))
        return self._combine_market_maps(kalshi_markets, polymarket_markets)

    def _adapter_statuses(self) -> list[dict]:
        return [
            self.kalshi_adapter.status(),
            self.polymarket_adapter.status(),
            self.secondary_adapter.status(),
            self.market_intel.consensus_adapter.status(),
        ]

    def _sync_market_intelligence_locked(self) -> list[dict]:
        adapter_statuses = self._adapter_statuses()
        self.market_intel.step(self.markets.values(), adapter_statuses)
        return adapter_statuses

    def _snapshot_locked(self) -> dict:
        adapter_statuses = self._sync_market_intelligence_locked()
        market_rows = [self._market_row_locked(market) for market in self.markets.values()]
        focus_ticker = self.strategy.focus_ticker if self.strategy.focus_ticker in self.markets else market_rows[0]["ticker"]
        focus_market = self._market_row_locked(self.markets[focus_ticker])
        positions = [
            self.positions[ticker].to_dict(self.markets[ticker].last_yes)
            for ticker in self.positions
            if self.positions[ticker].quantity != 0 or self.positions[ticker].realized_pnl != 0
        ]
        open_orders = [order.to_dict() for order in reversed(self.orders) if order.status == "resting"]
        recent_fills = [fill.to_dict() for fill in self.fills[:18]]
        recent_logs = [log.to_dict() for log in self.logs[:18]]
        realized = round(sum(position.realized_pnl for position in self.positions.values()), 2)
        unrealized = round(sum(position.mark(self.markets[ticker].last_yes) for ticker, position in self.positions.items()), 2)
        gross = round(sum(abs(position.quantity) * self.markets[ticker].last_yes for ticker, position in self.positions.items()), 2)
        return {
            "mode": self.mode,
            "summary": {
                "paperBalance": round(self.paper_balance + realized + unrealized, 2),
                "realizedPnl": realized,
                "unrealizedPnl": unrealized,
                "grossExposure": gross,
                "openOrders": len(open_orders),
                "positions": len(positions),
                "tradeCount": len(self.fills),
                "timestamp": now_iso(),
            },
            "strategy": {
                "enabled": self.strategy.enabled,
                "focusTicker": focus_ticker,
                "orderSize": self.strategy.order_size,
                "edgeThresholdCents": self.strategy.edge_threshold_cents,
                "profitTargetCents": self.strategy.profit_target_cents,
                "cooldownSeconds": self.strategy.cooldown_seconds,
                "maxOpenOrders": self.strategy.max_open_orders,
            },
            "risk": {
                "maxPositionPerMarket": self.risk.max_position_per_market,
                "maxGrossExposure": self.risk.max_gross_exposure,
                "maxDailyLoss": self.risk.max_daily_loss,
                "killSwitch": self.risk.kill_switch,
            },
            "broker": {
                "executionVenueKey": self.execution_venue_key,
                "executionVenueLabel": "Kalshi Paper",
                "mode": self.mode,
                "paperReady": True,
                "liveReady": False,
                "quantModel": self.quant_model.status(),
                "adapterStatuses": adapter_statuses,
                "operatorNotes": self.operator_notes,
            },
            "arb": self.arb_planner.snapshot(self.markets.values()),
            "diagnostics": {
                "strategy": self._strategy_diagnostics_locked(),
                "risk": self._risk_diagnostics_locked(gross, realized),
                "modelLab": self._model_lab_locked(market_rows),
                "liveGames": self.live_games.status(),
                "marketIntel": self.market_intel.status(),
            },
            "activeBets": self._active_bets_locked(),
            "scalpingSuggestions": self._scalping_suggestions_locked(),
            "focusMarket": focus_market,
            "markets": market_rows,
            "positions": positions,
            "openOrders": open_orders,
            "fills": recent_fills,
            "logs": recent_logs,
        }

    def _market_row_locked(self, market: Market) -> dict:
        row = market.to_dict()
        quant = self._market_quant_snapshot(market)
        depth = self.market_intel.depth_for(market)
        consensus = quant["consensus"]
        venue_comparison = self.market_intel.venue_comparison_for(market)
        fill_risk = self._fill_risk_snapshot(market, depth)
        live_game = None
        if isinstance(quant.get("scalpSignal"), dict):
            live_game = quant["scalpSignal"].get("game")
        source_stack = self.market_intel.source_stack_for(market, live_game, consensus, depth)
        why_signal = self.market_intel.why_signal_for(market, quant, fill_risk, depth, consensus)
        row.update(
            {
                "modelYes": round(quant["modelProbabilityPct"] / 100, 4),
                "edgeYesCents": quant["probabilityGapCents"],
                "modelSource": quant["modelSource"],
                "modelConfidence": quant["modelConfidence"],
                "modelNotes": quant["modelNotes"],
                "consensus": consensus,
                "consensusYes": round(consensus["fairProbability"], 4),
                "consensusEdgeCents": consensus["edgeToConsensusCents"],
                "hasCrossVenue": consensus["hasCrossVenue"],
                "venueComparison": venue_comparison,
                "sourceStack": source_stack,
                "dataQuality": source_stack["qualityLabel"],
                "dataQualityScore": source_stack["qualityScore"],
                "orderbookDepth": depth,
                "whySignal": why_signal,
                "baseModelYes": round(quant["baseModelProbabilityPct"] / 100, 4),
                "liveGameYes": None if quant["liveGameProbabilityPct"] is None else round(quant["liveGameProbabilityPct"] / 100, 4),
                "rawScalpEdgeCents": quant["rawScalpEdgeCents"],
                "requiredScalpEdgeCents": quant["requiredScalpEdgeCents"],
                "captureCents": quant["captureCents"],
                "scalpSignal": quant["scalpSignal"],
                "arbReadinessScore": quant["arbReadinessScore"],
                "probabilityGapCents": quant["probabilityGapCents"],
                "yesPassiveEvCents": quant["yesPassiveEvCents"],
                "yesCrossEvCents": quant["yesCrossEvCents"],
                "noPassiveEvCents": quant["noPassiveEvCents"],
                "noCrossEvCents": quant["noCrossEvCents"],
                "effectiveEdgeCents": quant["effectiveEdgeCents"],
                "marketType": self._market_type(market),
                "fillRisk": fill_risk,
                "liquidityScore": fill_risk["liquidityScore"],
                "priceHistory": list(self.price_history.get(market.ticker, []))[-60:],
            }
        )
        return row

    def _market_type(self, market: Market) -> str:
        text = " ".join([market.ticker, market.title, market.sport, market.league, market.matchup]).lower()
        if any(token in text for token in ("home runs", "hits?", "total bases", "rbis", "points?", "rebounds", "assists")):
            return "player_prop"
        if any(token in text for token in ("btc", "bitcoin", "eth", "ethereum", "crypto")):
            return "crypto"
        if any(token in text for token in ("temperature", "temp", "weather", "rain", "snow", "hurricane")):
            return "weather"
        if any(token in text for token in ("fed", "cpi", "inflation", "gdp", "recession", "rates")):
            return "macro"
        if any(token in text for token in ("nba", "nhl", "mlb", "nfl", "soccer", "winner", "game")):
            return "sports_game"
        return "general"

    def _fill_risk_snapshot(self, market: Market, depth: dict | None = None) -> dict:
        spread_cents = (market.ask_yes - market.bid_yes) * 100
        volume_component = min(38.0, math.log1p(max(0, market.volume)) * 3.0)
        liquidity_component = min(26.0, math.log1p(max(0, market.liquidity)) * 3.0)
        spread_component = max(0.0, 30.0 - spread_cents * 4.0)
        freshness_component = 6.0 if market.status == "LIVE" else 0.0
        liquidity_score = round(volume_component + liquidity_component + spread_component + freshness_component, 2)
        if depth:
            liquidity_score = round((liquidity_score * 0.7) + (float(depth.get("depthScore", 0.0)) * 0.3), 2)
        if liquidity_score >= 72:
            label = "easy"
            note = "Tight enough and active enough for beginner-sized paper orders."
        elif liquidity_score >= 46:
            label = "moderate"
            note = "Usable, but limit prices matter because spread or depth is not ideal."
        else:
            label = "thin"
            note = "Thin or wide market. Treat model edge as harder to capture."
        estimated_slippage_cents = round(max(0.2, spread_cents * 0.35 + max(0.0, 45.0 - liquidity_score) / 30), 2)
        if depth:
            estimated_slippage_cents = round(
                max(estimated_slippage_cents, float(depth.get("estimatedFiveLotSlippageCents", 0.0))),
                2,
            )
        return {
            "label": label,
            "liquidityScore": liquidity_score,
            "spreadCents": round(spread_cents, 2),
            "estimatedSlippageCents": estimated_slippage_cents,
            "note": note,
        }

    def set_mode(self, mode: Mode) -> dict:
        with self._lock:
            if mode == "live_scaffold":
                self.mode = "live_scaffold"
                self.strategy.enabled = False
                self._cancel_all_open_orders("Switched to live scaffold")
                self._log("warn", "Live scaffold armed without execution privileges.", "mode")
            else:
                self.mode = "paper"
                self._log("info", "Returned to paper mode.", "mode")
            return self._snapshot_locked()

    def update_strategy(self, payload: dict) -> dict:
        with self._lock:
            self.strategy.enabled = bool(payload.get("enabled", self.strategy.enabled))
            self.strategy.focus_ticker = payload.get("focusTicker", self.strategy.focus_ticker)
            self.strategy.order_size = max(1, min(10, int(payload.get("orderSize", self.strategy.order_size))))
            self.strategy.edge_threshold_cents = float(payload.get("edgeThresholdCents", self.strategy.edge_threshold_cents))
            self.strategy.profit_target_cents = float(payload.get("profitTargetCents", self.strategy.profit_target_cents))
            self.strategy.cooldown_seconds = max(1, min(120, int(payload.get("cooldownSeconds", self.strategy.cooldown_seconds))))
            self.strategy.max_open_orders = max(1, min(20, int(payload.get("maxOpenOrders", self.strategy.max_open_orders))))
            self._log(
                "info",
                f"Strategy {'enabled' if self.strategy.enabled else 'disabled'} on {self.strategy.focus_ticker}.",
                "strategy",
            )
            return self._snapshot_locked()

    def update_risk(self, payload: dict) -> dict:
        with self._lock:
            self.risk.max_position_per_market = max(1, min(100, int(payload.get("maxPositionPerMarket", self.risk.max_position_per_market))))
            self.risk.max_gross_exposure = float(payload.get("maxGrossExposure", self.risk.max_gross_exposure))
            self.risk.max_daily_loss = float(payload.get("maxDailyLoss", self.risk.max_daily_loss))
            self.risk.kill_switch = bool(payload.get("killSwitch", self.risk.kill_switch))
            if self.risk.kill_switch:
                self.strategy.enabled = False
                self._cancel_all_open_orders("Kill switch engaged")
                self._log("warn", "Kill switch engaged. Strategy halted and resting orders canceled.", "risk")
            else:
                self._log("info", "Risk controls updated.", "risk")
            return self._snapshot_locked()

    def place_order(self, payload: dict) -> dict:
        with self._lock:
            ticker = payload["ticker"]
            side = payload["side"]
            action = payload["action"]
            price = round(float(payload["price"]), 4)
            quantity = int(payload["quantity"])
            source = payload.get("source", "manual")
            post_only = bool(payload.get("postOnly", False))
            if ticker not in self.markets:
                raise ValueError("Unknown market ticker.")
            if quantity < 1:
                raise ValueError("Quantity must be at least 1.")
            if price <= 0.0 or price >= 1.0:
                raise ValueError("Price must be between 0 and 1.")
            if self.mode != "paper":
                raise RuntimeError("Live scaffold is not enabled for execution yet.")
            if self.risk.kill_switch:
                raise RuntimeError("Kill switch is engaged.")
            market = self.markets[ticker]
            if not self._risk_allows(ticker, side, action, price, quantity):
                raise RuntimeError("Risk gate blocked the order.")
            order = Order(
                ticker=ticker,
                side=side,
                action=action,
                price=price,
                quantity=quantity,
                source=source,
                post_only=post_only,
            )
            executable, fill_price = self._is_marketable(order, market)
            if post_only and executable:
                order.status = "rejected"
                order.reason = "Post-only would cross."
                order.updated_at = now_iso()
                self.orders.append(order)
                self._log("warn", f"Post-only order rejected on {ticker}.", "orders")
                return order.to_dict()
            self.orders.append(order)
            if executable:
                self._fill_order(order, fill_price, order.quantity)
            else:
                self._log(
                    "info",
                    f"Resting {action.upper()} {side.upper()} order posted on {ticker} @ {price:.2f}.",
                    "orders",
                )
            return order.to_dict()

    def cancel_order(self, order_id: str) -> dict:
        with self._lock:
            for order in self.orders:
                if order.order_id == order_id and order.status == "resting":
                    order.status = "canceled"
                    order.reason = "Canceled by operator"
                    order.updated_at = now_iso()
                    self._log("info", f"Canceled order {order_id} on {order.ticker}.", "orders")
                    return order.to_dict()
        raise ValueError("Resting order not found.")

    def emergency_stop(self) -> dict:
        with self._lock:
            self.strategy.enabled = False
            self.risk.kill_switch = True
            self._cancel_all_open_orders("Emergency stop")
            self._log("error", "Emergency stop hit. Strategy disabled and orders canceled.", "risk")
            return self._snapshot_locked()

    def reset_paper(self) -> dict:
        with self._lock:
            focus_ticker = self.strategy.focus_ticker
            self.mode = "paper"
            self.paper_balance = 2500.0
            self.strategy = StrategyConfig(focus_ticker=focus_ticker)
            self.risk = RiskSettings()
            self.markets = self._bootstrap_market_adapters()
            self.live_games.step(self.markets.values())
            self._sync_market_intelligence_locked()
            self.positions = {
                ticker: Position(ticker=ticker, title=market.title) for ticker, market in self.markets.items()
            }
            self._align_focus_ticker()
            self.orders.clear()
            self.fills.clear()
            self.logs.clear()
            self.last_strategy_action.clear()
            self._log("info", "Paper book reset.", "reset")
            return self._snapshot_locked()

    def refresh_markets(self) -> dict:
        with self._lock:
            kalshi_current = self._markets_for_venue("kalshi")
            polymarket_current = self._markets_for_venue("polymarket")
            refreshed_kalshi = self.kalshi_adapter.force_refresh(kalshi_current) or kalshi_current
            refreshed_polymarket = self.polymarket_adapter.force_refresh(polymarket_current) or polymarket_current
            self._reconcile_markets(self._combine_market_maps(refreshed_kalshi, refreshed_polymarket))
            self.live_games.step(self.markets.values())
            self._sync_market_intelligence_locked()
            self._log(
                "info",
                f"Refreshed {len(refreshed_kalshi)} Kalshi and {len(refreshed_polymarket)} Polymarket markets.",
                "markets",
            )
            return self._snapshot_locked()

    def _reconcile_markets(self, refreshed_markets: dict[str, Market]) -> None:
        open_order_tickers = {order.ticker for order in self.orders if order.status == "resting"}
        active_position_tickers = {ticker for ticker, position in self.positions.items() if position.quantity != 0}
        preserved_markets: dict[str, Market] = {}
        for ticker in open_order_tickers | active_position_tickers:
            if ticker in refreshed_markets or ticker not in self.markets:
                continue
            preserved = self.markets[ticker]
            preserved.status = "STALE"
            preserved.notes = "Market rotated out of the latest live snapshot but is preserved because the paper book still references it."
            preserved.updated_at = now_iso()
            preserved_markets[ticker] = preserved
        self.markets = dict(refreshed_markets)
        self.markets.update(preserved_markets)
        for ticker, market in self.markets.items():
            if ticker not in self.positions:
                self.positions[ticker] = Position(ticker=ticker, title=market.title)
            else:
                self.positions[ticker].title = market.title
        for ticker in list(self.positions):
            position = self.positions[ticker]
            if ticker not in self.markets and position.quantity == 0 and position.realized_pnl == 0:
                del self.positions[ticker]
        for order in self.orders:
            if order.status == "resting" and order.ticker not in self.markets:
                order.status = "canceled"
                order.reason = "Market no longer in active live snapshot"
                order.updated_at = now_iso()
        self._align_focus_ticker()
        self._sync_market_intelligence_locked()
        self._record_market_history()

    def _record_market_history(self) -> None:
        timestamp = now_iso()
        active_tickers = set(self.markets)
        for ticker in list(self.price_history):
            if ticker not in active_tickers:
                del self.price_history[ticker]
        for ticker, market in self.markets.items():
            history = self.price_history.setdefault(ticker, deque(maxlen=120))
            mid_yes = (market.bid_yes + market.ask_yes) / 2
            if history and history[-1]["midYes"] == round(mid_yes, 4) and history[-1]["volume"] == market.volume:
                continue
            quant = self._market_quant_snapshot(market)
            history.append(
                {
                    "timestamp": timestamp,
                    "bidYes": round(market.bid_yes, 4),
                    "askYes": round(market.ask_yes, 4),
                    "midYes": round(mid_yes, 4),
                    "modelYes": round(quant["modelProbabilityPct"] / 100, 4),
                    "edgeCents": quant["probabilityGapCents"],
                    "spreadCents": quant["spreadCents"],
                    "volume": market.volume,
                }
            )

    def _model_lab_locked(self, market_rows: list[dict]) -> dict:
        if not market_rows:
            return {
                "status": "empty",
                "proxyBrier": None,
                "bucketCount": 0,
                "buckets": [],
                "backtest": {"trades": 0, "proxyPnlCents": 0.0, "winRatePct": None},
                "sourceQuality": {},
            }
        buckets: dict[int, list[dict]] = {}
        proxy_errors = []
        quality_values = []
        consensus_covered = 0
        cross_venue_covered = 0
        depth_scores = []
        for market in market_rows:
            model_pct = float(market.get("modelYes", 0.5)) * 100
            mid_pct = float(market.get("midYes", 0.5)) * 100
            bucket = int(model_pct // 10) * 10
            buckets.setdefault(bucket, []).append(market)
            proxy_errors.append(((model_pct - mid_pct) / 100) ** 2)
            quality_values.append(float(market.get("dataQualityScore", 0.0)))
            consensus = market.get("consensus") or {}
            if consensus.get("sourceCount", 0):
                consensus_covered += 1
            if consensus.get("hasCrossVenue"):
                cross_venue_covered += 1
            depth = market.get("orderbookDepth") or {}
            depth_scores.append(float(depth.get("depthScore", 0.0)))
        bucket_rows = []
        for bucket, items in sorted(buckets.items()):
            bucket_rows.append(
                {
                    "label": f"{bucket}-{bucket + 10}%",
                    "count": len(items),
                    "avgModelPct": round(sum(float(item.get("modelYes", 0.5)) * 100 for item in items) / len(items), 2),
                    "avgMarketPct": round(sum(float(item.get("midYes", 0.5)) * 100 for item in items) / len(items), 2),
                    "avgEdgeCents": round(sum(float(item.get("edgeYesCents", 0.0)) for item in items) / len(items), 2),
                }
            )
        trade_results = []
        for market in market_rows:
            history = market.get("priceHistory") or []
            if len(history) < 2:
                continue
            edge_cents = float(market.get("edgeYesCents", 0.0))
            if abs(edge_cents) < 1.0:
                continue
            start = float(history[0].get("midYes", market.get("midYes", 0.5)))
            end = float(history[-1].get("midYes", market.get("midYes", 0.5)))
            direction = 1 if edge_cents > 0 else -1
            trade_results.append((end - start) * 100 * direction)
        wins = len([value for value in trade_results if value > 0])
        total_markets = max(1, len(market_rows))
        depth_avg = round(sum(depth_scores) / len(depth_scores), 1) if depth_scores else 0.0
        quality_avg = round(sum(quality_values) / len(quality_values), 2) if quality_values else 0.0
        return {
            "status": "proxy_until_resolved_history",
            "proxyBrier": round(sum(proxy_errors) / len(proxy_errors), 4),
            "bucketCount": len(bucket_rows),
            "buckets": bucket_rows,
            "backtest": {
                "trades": len(trade_results),
                "proxyPnlCents": round(sum(trade_results), 2),
                "avgProxyPnlCents": round(sum(trade_results) / len(trade_results), 2) if trade_results else 0.0,
                "winRatePct": round((wins / len(trade_results)) * 100, 1) if trade_results else None,
            },
            "sourceQuality": {
                "avgDataQualityScore": quality_avg,
                "consensusCoveragePct": round((consensus_covered / total_markets) * 100, 1),
                "crossVenueCoveragePct": round((cross_venue_covered / total_markets) * 100, 1),
                "avgDepthScore": depth_avg,
                "externalConsensusPoints": self.market_intel.consensus_adapter.status().get("pointCount", 0),
            },
            "notes": [
                "Calibration is a live proxy against market midpoints until resolved outcomes are stored.",
                "Backtest uses available in-memory price history and treats 1c+ model gaps as paper signals.",
                "Source quality tracks depth, quote freshness, consensus coverage, and cross-venue mapping.",
            ],
        }

    def _align_focus_ticker(self) -> None:
        if not self.markets:
            return
        if self.strategy.focus_ticker not in self.markets:
            self.strategy.focus_ticker = next(iter(self.markets))

    def _risk_allows(self, ticker: str, side: str, action: str, price: float, quantity: int) -> bool:
        position = self.positions[ticker]
        signed_qty, _ = yes_equivalent(side, action, price, quantity)
        projected_qty = position.quantity + signed_qty
        if abs(projected_qty) > self.risk.max_position_per_market:
            self._log("warn", f"Order blocked: projected position exceeds cap on {ticker}.", "risk")
            return False
        gross_exposure = self._projected_gross_exposure(ticker, signed_qty)
        if gross_exposure > self.risk.max_gross_exposure:
            self._log("warn", "Order blocked: gross exposure limit would be exceeded.", "risk")
            return False
        realized = sum(position.realized_pnl for position in self.positions.values())
        if realized <= -abs(self.risk.max_daily_loss):
            self._log("warn", "Order blocked: daily loss cap already breached.", "risk")
            return False
        return True

    def _is_marketable(self, order: Order, market: Market) -> tuple[bool, float]:
        if order.side == "yes" and order.action == "buy":
            return order.price >= market.ask_yes, market.ask_yes
        if order.side == "yes" and order.action == "sell":
            return order.price <= market.bid_yes, market.bid_yes
        ask_no = round(1 - market.bid_yes, 4)
        bid_no = round(1 - market.ask_yes, 4)
        if order.side == "no" and order.action == "buy":
            return order.price >= ask_no, ask_no
        return order.price <= bid_no, bid_no

    def _fill_order(self, order: Order, fill_price: float, quantity: int) -> None:
        order.filled_quantity += quantity
        order.avg_fill_price = fill_price if order.avg_fill_price is None else order.avg_fill_price
        order.status = "filled" if order.open_quantity() == 0 else "resting"
        order.updated_at = now_iso()
        fill = Fill(
            order_id=order.order_id,
            ticker=order.ticker,
            side=order.side,
            action=order.action,
            quantity=quantity,
            price=fill_price,
            source=order.source,
        )
        self.fills.insert(0, fill)
        self.fills = self.fills[:100]
        self._apply_fill_to_position(fill)
        self._log(
            "success",
            f"Filled {quantity} {order.side.upper()} {order.action.upper()} on {order.ticker} @ {fill_price:.2f}.",
            "fills",
        )

    def _apply_fill_to_position(self, fill: Fill) -> None:
        position = self.positions[fill.ticker]
        signed_qty, yes_price = yes_equivalent(fill.side, fill.action, fill.price, fill.quantity)
        existing_qty = position.quantity
        if existing_qty == 0 or (existing_qty > 0) == (signed_qty > 0):
            new_qty = existing_qty + signed_qty
            if abs(new_qty) > 0:
                total_cost = abs(existing_qty) * position.avg_yes_price + abs(signed_qty) * yes_price
                position.avg_yes_price = total_cost / abs(new_qty)
            else:
                position.avg_yes_price = 0.0
            position.quantity = new_qty
            return

        closing_qty = min(abs(existing_qty), abs(signed_qty))
        position.realized_pnl += closing_qty * (yes_price - position.avg_yes_price) * (1 if existing_qty > 0 else -1)
        net_qty = existing_qty + signed_qty
        if net_qty == 0:
            position.quantity = 0
            position.avg_yes_price = 0.0
            return
        if abs(signed_qty) > abs(existing_qty):
            position.quantity = net_qty
            position.avg_yes_price = yes_price
        else:
            position.quantity = net_qty

    def _run_strategy(self) -> None:
        if not self.strategy.enabled or self.mode != "paper" or self.risk.kill_switch:
            return
        if len([order for order in self.orders if order.status == "resting"]) >= self.strategy.max_open_orders:
            return
        ticker = self.strategy.focus_ticker
        if ticker not in self.markets:
            return
        market = self.markets[ticker]
        position = self.positions[ticker]
        now_ts = utc_now().timestamp()
        last_action = self.last_strategy_action.get(ticker, 0.0)
        if now_ts - last_action < self.strategy.cooldown_seconds:
            return
        quant = self._market_quant_snapshot(market)
        edge_cents = quant["probabilityGapCents"]
        target = self.strategy.profit_target_cents
        threshold = self.strategy.edge_threshold_cents
        if position.quantity == 0:
            scalp_signal = quant.get("scalpSignal") or {}
            if scalp_signal.get("tone") == "ready":
                side = str(scalp_signal.get("side") or ("yes" if edge_cents >= 0 else "no"))
                price = market.bid_yes if side == "yes" else 1 - market.ask_yes
                self._submit_strategy_order(
                    {
                        "ticker": ticker,
                        "side": side,
                        "action": "buy",
                        "price": price,
                        "quantity": self.strategy.order_size,
                        "source": "live_scalp",
                        "postOnly": False,
                    },
                    ticker,
                    now_ts,
                )
            elif edge_cents >= threshold:
                self._submit_strategy_order(
                    {
                        "ticker": ticker,
                        "side": "yes",
                        "action": "buy",
                        "price": market.bid_yes,
                        "quantity": self.strategy.order_size,
                        "source": "strategy",
                        "postOnly": False,
                    },
                    ticker,
                    now_ts,
                )
            elif edge_cents <= -threshold:
                self._submit_strategy_order(
                    {
                        "ticker": ticker,
                        "side": "no",
                        "action": "buy",
                        "price": 1 - market.ask_yes,
                        "quantity": self.strategy.order_size,
                        "source": "strategy",
                        "postOnly": False,
                    },
                    ticker,
                    now_ts,
                )
            return

        current_mid = quant["eventProbabilityPct"] / 100
        if position.quantity > 0 and (current_mid - position.avg_yes_price) * 100 >= target:
            self._submit_strategy_order(
                {
                    "ticker": ticker,
                    "side": "yes",
                    "action": "sell",
                    "price": market.bid_yes,
                    "quantity": min(abs(position.quantity), self.strategy.order_size),
                    "source": "strategy",
                    "postOnly": False,
                },
                ticker,
                now_ts,
            )
        elif position.quantity < 0 and (position.avg_yes_price - current_mid) * 100 >= target:
            self._submit_strategy_order(
                {
                    "ticker": ticker,
                    "side": "no",
                    "action": "sell",
                    "price": 1 - market.ask_yes,
                    "quantity": min(abs(position.quantity), self.strategy.order_size),
                    "source": "strategy",
                    "postOnly": False,
                },
                ticker,
                now_ts,
            )

    def _submit_strategy_order(self, payload: dict, ticker: str, now_ts: float) -> None:
        try:
            self.place_order(payload)
        except (RuntimeError, ValueError) as exc:
            self._log("warn", f"Strategy order skipped on {ticker}: {exc}", "strategy")
        finally:
            self.last_strategy_action[ticker] = now_ts

    def _try_fill_resting_orders(self) -> None:
        now = utc_now()
        for order in self.orders:
            if order.status != "resting":
                continue
            market = self.markets.get(order.ticker)
            if market is None:
                order.status = "canceled"
                order.reason = "Market unavailable"
                order.updated_at = now_iso()
                continue
            executable, fill_price = self._is_marketable(order, market)
            age_seconds = (now - datetime.fromisoformat(order.created_at)).total_seconds()
            if age_seconds > 45:
                order.status = "canceled"
                order.reason = "Stale order timeout"
                order.updated_at = now_iso()
                continue
            if executable or self.kalshi_adapter.random.random() < 0.12:
                resting_fill = fill_price if executable else order.price
                self._fill_order(order, resting_fill, order.open_quantity())

    def _cancel_all_open_orders(self, reason: str) -> None:
        for order in self.orders:
            if order.status == "resting":
                order.status = "canceled"
                order.reason = reason
                order.updated_at = now_iso()

    def _projected_gross_exposure(self, ticker: str, signed_qty: int) -> float:
        projected_quantities = {position.ticker: position.quantity for position in self.positions.values()}
        for order in self.orders:
            if order.status != "resting":
                continue
            order_qty, _ = yes_equivalent(order.side, order.action, order.price, order.open_quantity())
            projected_quantities[order.ticker] = projected_quantities.get(order.ticker, 0) + order_qty
        projected_quantities[ticker] = projected_quantities.get(ticker, 0) + signed_qty
        return sum(
            abs(quantity) * self.markets[market_ticker].last_yes
            for market_ticker, quantity in projected_quantities.items()
            if quantity and market_ticker in self.markets
        )

    def _market_quant_snapshot(self, market: Market) -> dict:
        mid_yes = (market.bid_yes + market.ask_yes) / 2
        bid_no = 1 - market.ask_yes
        ask_no = 1 - market.bid_yes
        estimate = self.quant_model.estimate(market)
        consensus = self.market_intel.consensus_for(market)
        consensus_yes = float(consensus["fairProbability"])
        consensus_weight = clamp(
            float(consensus.get("confidence", 0.0)) * (0.16 if estimate.source == "xgboost" else 0.24),
            0.0,
            0.22,
        )
        base_model_yes = clamp(
            estimate.probability * (1 - consensus_weight) + consensus_yes * consensus_weight,
            0.01,
            0.99,
        )
        live_game = self.live_games.match_market(market)
        scalp_signal = self.live_scalp_model.analyze(market, base_model_yes, live_game)
        model_yes = scalp_signal.fair_probability
        model_no = 1 - model_yes
        yes_passive_ev = (model_yes - market.bid_yes) * 100
        yes_cross_ev = (model_yes - market.ask_yes) * 100
        no_passive_ev = (model_no - bid_no) * 100
        no_cross_ev = (model_no - ask_no) * 100
        source_bits = [estimate.source]
        if consensus_weight > 0.03:
            source_bits.append("consensus")
        if scalp_signal.has_live_game:
            source_bits.append("live_game")
        model_source = "+".join(source_bits)
        model_confidence = clamp(
            estimate.confidence
            + float(consensus.get("confidence", 0.0)) * 0.08
            + (0.04 if consensus.get("hasCrossVenue") else 0.0)
            + (0.05 if scalp_signal.has_live_game else 0.0),
            0.05,
            0.96,
        )
        effective_edge_cents = (model_yes - mid_yes) * 100
        effective_edge_cents -= max(0.0, (market.ask_yes - market.bid_yes) * 100 * 0.35)
        live_game_probability_pct = None
        if scalp_signal.has_live_game and scalp_signal.game:
            game_probability, _ = scalp_signal.game.target_probability(market)
            live_game_probability_pct = round(game_probability * 100, 2)
        return {
            "eventProbabilityPct": round(mid_yes * 100, 2),
            "modelProbabilityPct": round(model_yes * 100, 2),
            "baseModelProbabilityPct": round(base_model_yes * 100, 2),
            "rawModelProbabilityPct": round(estimate.probability * 100, 2),
            "consensusProbabilityPct": consensus["fairProbabilityPct"],
            "liveGameProbabilityPct": live_game_probability_pct,
            "probabilityGapCents": round((model_yes - mid_yes) * 100, 2),
            "effectiveEdgeCents": round(effective_edge_cents, 2),
            "canonicalId": market.canonical_id,
            "venueKey": market.venue_key,
            "arbReadinessScore": self._arb_readiness_score(market),
            "modelSource": model_source,
            "modelConfidence": round(model_confidence, 2),
            "modelNotes": f"{estimate.notes} Consensus blend weight {consensus_weight:.0%}.",
            "consensus": consensus,
            "scalpSignal": scalp_signal.to_dict(),
            "rawScalpEdgeCents": round(scalp_signal.raw_edge_cents, 2),
            "requiredScalpEdgeCents": round(scalp_signal.required_edge_cents, 2),
            "captureCents": round(scalp_signal.capture_cents, 2),
            "spreadCents": round((market.ask_yes - market.bid_yes) * 100, 2),
            "yesPassiveEvCents": round(yes_passive_ev, 2),
            "yesCrossEvCents": round(yes_cross_ev, 2),
            "noPassiveEvCents": round(no_passive_ev, 2),
            "noCrossEvCents": round(no_cross_ev, 2),
            "bidNo": round(bid_no, 4),
            "askNo": round(ask_no, 4),
        }

    def _arb_readiness_score(self, market: Market) -> float:
        spread_cents = (market.ask_yes - market.bid_yes) * 100
        volume_score = min(35.0, market.volume / 2500)
        liquidity_score = min(25.0, market.liquidity / 1000)
        spread_score = max(0.0, 30.0 - spread_cents * 2.0)
        freshness_score = 10.0 if market.status == "LIVE" else 0.0
        return round(volume_score + liquidity_score + spread_score + freshness_score, 2)

    def _timing_from_quant(self, market: Market, quant: dict) -> dict:
        threshold = self.strategy.edge_threshold_cents
        if quant["yesPassiveEvCents"] >= quant["noPassiveEvCents"]:
            side = "yes"
            passive_ev = quant["yesPassiveEvCents"]
            cross_ev = quant["yesCrossEvCents"]
            passive_price = market.bid_yes
            marketable_price = market.ask_yes
            probability_view = "Model is above the traded event probability."
        else:
            side = "no"
            passive_ev = quant["noPassiveEvCents"]
            cross_ev = quant["noCrossEvCents"]
            passive_price = quant["bidNo"]
            marketable_price = quant["askNo"]
            probability_view = "Model is below the traded event probability."

        hours = market.hours_to_close
        spread = quant["spreadCents"]
        time_bonus = 0.0
        if hours is not None:
            if hours <= 6:
                time_bonus = 16.0
            elif hours <= 24:
                time_bonus = 14.0
            elif hours <= 48:
                time_bonus = 11.0
            elif hours <= 168:
                time_bonus = 4.0
        score = (
            passive_ev * 11
            + max(0.0, cross_ev) * 7
            + time_bonus
            + min(14.0, market.volume / 1500)
            + min(8.0, market.liquidity / 800)
            - max(0.0, spread - 6) * 2.5
        )
        if spread >= 14:
            label = "Wait for tighter spread"
            tone = "caution"
            reason = f"{probability_view} Spread is {spread:.1f}c, so timing is expensive."
        elif passive_ev >= threshold and cross_ev >= max(0.5, threshold * 0.3):
            label = "Entry ready"
            tone = "ready"
            reason = f"{probability_view} Passive and marketable EV are both positive."
        elif passive_ev >= threshold:
            label = "Post passive"
            tone = "ready"
            reason = f"{probability_view} Passive EV is {passive_ev:.1f}c; crossing gives up too much spread."
        elif passive_ev >= threshold * 0.65 and (hours is None or hours <= 48):
            label = "Watch next tick"
            tone = "watch"
            reason = f"{probability_view} Edge is close to the entry threshold."
        elif hours is not None and hours > 168:
            label = "Low urgency"
            tone = "quiet"
            reason = "Resolution is still far away, so timing pressure is low."
        else:
            label = "Wait"
            tone = "quiet"
            reason = "Probability edge is below the entry threshold."

        if spread >= 14:
            score -= 300 + spread
        elif tone == "ready":
            score += 20
        elif tone == "watch":
            score += 8
        if hours is not None and hours > 168:
            score -= 12
        scalp_signal = quant.get("scalpSignal") or {}
        if scalp_signal.get("tone") == "ready":
            label = "Live scalp entry"
            tone = "ready"
            side = scalp_signal.get("side", side)
            reason = scalp_signal.get("reason", reason)
            score += 55 + max(0.0, float(scalp_signal.get("captureCents") or 0.0)) * 8
        elif scalp_signal.get("tone") == "watch":
            score += 12

        return {
            "ticker": market.ticker,
            "title": market.title,
            "matchup": market.matchup,
            "outcome": market.score,
            "side": side,
            "action": "buy",
            "timingLabel": label,
            "tone": tone,
            "reason": reason,
            "score": round(score, 2),
            "passivePrice": round(passive_price, 4),
            "marketablePrice": round(marketable_price, 4),
            "passiveEvCents": round(passive_ev, 2),
            "crossEvCents": round(cross_ev, 2),
            "eventProbabilityPct": quant["eventProbabilityPct"],
            "modelProbabilityPct": quant["modelProbabilityPct"],
            "canonicalId": quant["canonicalId"],
            "venueKey": quant["venueKey"],
            "arbReadinessScore": quant["arbReadinessScore"],
            "modelSource": quant["modelSource"],
            "modelConfidence": quant["modelConfidence"],
            "probabilityGapCents": quant["probabilityGapCents"],
            "effectiveEdgeCents": quant["effectiveEdgeCents"],
            "consensusProbabilityPct": quant["consensusProbabilityPct"],
            "consensusEdgeCents": quant["consensus"]["edgeToConsensusCents"],
            "hasCrossVenue": quant["consensus"]["hasCrossVenue"],
            "rawScalpEdgeCents": quant["rawScalpEdgeCents"],
            "requiredScalpEdgeCents": quant["requiredScalpEdgeCents"],
            "captureCents": quant["captureCents"],
            "scalpSignal": scalp_signal,
            "spreadCents": spread,
            "hoursToClose": market.hours_to_close,
            "resolutionBucket": market.resolution_bucket,
        }

    def _active_bets_locked(self) -> list[dict]:
        resting_by_ticker: dict[str, list[Order]] = {}
        for order in self.orders:
            if order.status == "resting":
                resting_by_ticker.setdefault(order.ticker, []).append(order)
        active_tickers = {
            ticker
            for ticker, position in self.positions.items()
            if position.quantity != 0 or ticker in resting_by_ticker
        }
        active_bets: list[dict] = []
        for ticker in active_tickers:
            market = self.markets.get(ticker)
            position = self.positions.get(ticker)
            if market is None or position is None:
                continue
            quant = self._market_quant_snapshot(market)
            current_yes = quant["eventProbabilityPct"] / 100
            model_yes = quant["modelProbabilityPct"] / 100
            quantity = position.quantity
            target = self.strategy.profit_target_cents
            target_progress = 0.0
            target_remaining = target
            suggested_exit_price = None
            next_action = "Wait"
            timing_label = "Working order" if quantity == 0 else "Let it work"
            tone = "quiet" if quantity == 0 else "watch"
            timing_reason = "Resting paper order is waiting for a fill."
            target_probability_pct = None
            remaining_edge_cents = 0.0

            if quantity > 0:
                target_progress = (current_yes - position.avg_yes_price) * 100
                target_remaining = max(0.0, target - target_progress)
                target_probability_pct = min(99.0, (position.avg_yes_price * 100) + target)
                remaining_edge_cents = (model_yes - current_yes) * 100
                suggested_exit_price = market.bid_yes
                next_action = "Sell YES"
                if target_progress >= target and remaining_edge_cents <= 0:
                    timing_label = "Take profit"
                    tone = "ready"
                    timing_reason = "Target is hit and model probability no longer supports waiting."
                elif target_progress >= target:
                    timing_label = "Trim winner"
                    tone = "ready"
                    timing_reason = "Target is hit, but model probability still leaves some room."
                elif remaining_edge_cents < -1:
                    timing_label = "Protect"
                    tone = "caution"
                    timing_reason = "Model probability moved against the YES position."
                elif target_progress >= target * 0.5 and remaining_edge_cents > 0:
                    timing_label = "Hold for target"
                    tone = "watch"
                    timing_reason = "P/L is improving and model probability still supports the position."
                else:
                    timing_reason = "Position is below target and probability support is not decisive."
            elif quantity < 0:
                target_progress = (position.avg_yes_price - current_yes) * 100
                target_remaining = max(0.0, target - target_progress)
                target_probability_pct = max(1.0, (position.avg_yes_price * 100) - target)
                remaining_edge_cents = (current_yes - model_yes) * 100
                suggested_exit_price = round(1 - market.ask_yes, 4)
                next_action = "Sell NO"
                if target_progress >= target and remaining_edge_cents <= 0:
                    timing_label = "Take profit"
                    tone = "ready"
                    timing_reason = "Target is hit and model probability no longer supports waiting."
                elif target_progress >= target:
                    timing_label = "Trim winner"
                    tone = "ready"
                    timing_reason = "Target is hit, but model probability still leans toward NO."
                elif remaining_edge_cents < -1:
                    timing_label = "Protect"
                    tone = "caution"
                    timing_reason = "Model probability moved against the NO position."
                elif target_progress >= target * 0.5 and remaining_edge_cents > 0:
                    timing_label = "Hold for target"
                    tone = "watch"
                    timing_reason = "P/L is improving and model probability still supports the position."
                else:
                    timing_reason = "Position is below target and probability support is not decisive."

            open_orders = [
                {
                    "orderId": order.order_id,
                    "side": order.side,
                    "action": order.action,
                    "price": round(order.price, 4),
                    "openQuantity": order.open_quantity(),
                    "source": order.source,
                }
                for order in resting_by_ticker.get(ticker, [])
            ]
            active_bets.append(
                {
                    "ticker": ticker,
                    "title": market.title,
                    "matchup": market.matchup,
                    "outcome": market.score,
                    "direction": position.directional_label(),
                    "quantity": quantity,
                    "avgYesPrice": round(position.avg_yes_price, 4),
                    "eventProbabilityPct": quant["eventProbabilityPct"],
                    "modelProbabilityPct": quant["modelProbabilityPct"],
                    "canonicalId": quant["canonicalId"],
                    "venueKey": quant["venueKey"],
                    "arbReadinessScore": quant["arbReadinessScore"],
                    "modelSource": quant["modelSource"],
                    "modelConfidence": quant["modelConfidence"],
                    "consensusProbabilityPct": quant["consensusProbabilityPct"],
                    "consensusEdgeCents": quant["consensus"]["edgeToConsensusCents"],
                    "hasCrossVenue": quant["consensus"]["hasCrossVenue"],
                    "effectiveEdgeCents": quant["effectiveEdgeCents"],
                    "targetProbabilityPct": None if target_probability_pct is None else round(target_probability_pct, 2),
                    "targetProgressCents": round(target_progress, 2),
                    "targetRemainingCents": round(target_remaining, 2),
                    "remainingEdgeCents": round(remaining_edge_cents, 2),
                    "unrealizedPnl": round(position.mark(current_yes), 2),
                    "realizedPnl": round(position.realized_pnl, 2),
                    "grossNotional": round(abs(quantity) * current_yes, 2),
                    "suggestedExitPrice": suggested_exit_price,
                    "nextAction": next_action,
                    "timingLabel": timing_label,
                    "timingTone": tone,
                    "timingReason": timing_reason,
                    "openOrders": open_orders,
                    "openOrderCount": len(open_orders),
                    "spreadCents": quant["spreadCents"],
                    "hoursToClose": market.hours_to_close,
                    "resolutionBucket": market.resolution_bucket,
                }
            )
        return sorted(
            active_bets,
            key=lambda bet: (abs(bet["quantity"]), bet["openOrderCount"], bet["targetProgressCents"]),
            reverse=True,
        )

    def _scalping_suggestions_locked(self) -> list[dict]:
        suggestions = [
            self._timing_from_quant(market, self._market_quant_snapshot(market))
            for market in self.markets.values()
        ]
        suggestions.sort(key=lambda suggestion: suggestion["score"], reverse=True)
        return suggestions[:18]

    def _strategy_diagnostics_locked(self) -> dict:
        if not self.markets:
            return {
                "status": "no_markets",
                "signal": "hold",
                "reason": "No markets are loaded.",
                "suggestedOrder": None,
            }
        focus_ticker = self.strategy.focus_ticker if self.strategy.focus_ticker in self.markets else next(iter(self.markets))
        market = self.markets[focus_ticker]
        position = self.positions[focus_ticker]
        quant = self._market_quant_snapshot(market)
        now_ts = utc_now().timestamp()
        last_action = self.last_strategy_action.get(focus_ticker, 0.0)
        cooldown_remaining = max(0, round(self.strategy.cooldown_seconds - (now_ts - last_action)))
        resting_count = len([order for order in self.orders if order.status == "resting"])
        edge_cents = quant["probabilityGapCents"]
        current_mid = quant["eventProbabilityPct"] / 100
        target_progress = 0.0
        suggested_order = None
        signal = "hold"
        reason = "Waiting for edge or profit target."
        status = "ready"

        if self.mode != "paper":
            status = "live_scaffold"
            reason = "Live scaffold mode blocks execution."
        elif self.risk.kill_switch:
            status = "risk_halted"
            reason = "Kill switch is engaged."
        elif not self.strategy.enabled:
            status = "disabled"
            reason = "Strategy loop is disabled."
        elif cooldown_remaining > 0:
            status = "cooldown"
            reason = "Cooldown is active after the last strategy action."
        elif resting_count >= self.strategy.max_open_orders:
            status = "order_capacity_full"
            reason = "Max open strategy order capacity is in use."
        elif position.quantity == 0:
            if edge_cents >= self.strategy.edge_threshold_cents:
                signal = "buy_yes"
                reason = "YES edge is above threshold."
                suggested_order = {
                    "side": "yes",
                    "action": "buy",
                    "price": round(market.bid_yes, 4),
                    "quantity": self.strategy.order_size,
                }
            elif edge_cents <= -self.strategy.edge_threshold_cents:
                signal = "buy_no"
                reason = "NO edge is above threshold."
                suggested_order = {
                    "side": "no",
                    "action": "buy",
                    "price": round(1 - market.ask_yes, 4),
                    "quantity": self.strategy.order_size,
                }
        elif position.quantity > 0:
            target_progress = (current_mid - position.avg_yes_price) * 100
            if target_progress >= self.strategy.profit_target_cents:
                signal = "sell_yes"
                reason = "Long YES profit target is available."
                suggested_order = {
                    "side": "yes",
                    "action": "sell",
                    "price": round(market.bid_yes, 4),
                    "quantity": min(abs(position.quantity), self.strategy.order_size),
                }
        else:
            target_progress = (position.avg_yes_price - current_mid) * 100
            if target_progress >= self.strategy.profit_target_cents:
                signal = "sell_no"
                reason = "Long NO profit target is available."
                suggested_order = {
                    "side": "no",
                    "action": "sell",
                    "price": round(1 - market.ask_yes, 4),
                    "quantity": min(abs(position.quantity), self.strategy.order_size),
                }

        return {
            "status": status,
            "signal": signal,
            "reason": reason,
            "ticker": focus_ticker,
            "edgeCents": round(edge_cents, 2),
            "modelSource": quant["modelSource"],
            "modelConfidence": quant["modelConfidence"],
            "thresholdCents": self.strategy.edge_threshold_cents,
            "profitTargetCents": self.strategy.profit_target_cents,
            "targetProgressCents": round(target_progress, 2),
            "cooldownRemainingSeconds": cooldown_remaining,
            "restingOrders": resting_count,
            "maxOpenOrders": self.strategy.max_open_orders,
            "positionQuantity": position.quantity,
            "positionDirection": position.directional_label(),
            "suggestedOrder": suggested_order,
        }

    def _risk_diagnostics_locked(self, gross_exposure: float, realized_pnl: float) -> dict:
        max_position_used = max((abs(position.quantity) for position in self.positions.values()), default=0)
        daily_loss_used = max(0.0, -realized_pnl)
        return {
            "grossExposurePct": round((gross_exposure / self.risk.max_gross_exposure) * 100, 1)
            if self.risk.max_gross_exposure
            else 0.0,
            "maxPositionPct": round((max_position_used / self.risk.max_position_per_market) * 100, 1)
            if self.risk.max_position_per_market
            else 0.0,
            "dailyLossPct": round((daily_loss_used / self.risk.max_daily_loss) * 100, 1)
            if self.risk.max_daily_loss
            else 0.0,
            "dailyLossRemaining": round(max(0.0, self.risk.max_daily_loss - daily_loss_used), 2),
            "maxPositionUsed": max_position_used,
        }

    def _log(self, level: str, message: str, context: str = "") -> None:
        self.logs.insert(0, ActivityLog(level=level, message=message, context=context))
        self.logs = self.logs[:100]
