from __future__ import annotations

import threading
from datetime import datetime, timezone

from .adapters import KalshiPaperAdapter, SecondaryVenueScaffoldAdapter
from .arb import CrossVenueArbPlanner
from .models import (
    ActivityLog,
    Fill,
    Market,
    Mode,
    Order,
    Position,
    RiskSettings,
    StrategyConfig,
    now_iso,
)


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
        self.secondary_adapter = SecondaryVenueScaffoldAdapter()
        self.arb_planner = CrossVenueArbPlanner()
        self.markets = self.kalshi_adapter.bootstrap_markets()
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
            "Second-venue support is intentionally scaffolded behind a separate adapter boundary so we can add cross-exchange scans later without touching the operator UI.",
            "Arb logic is future-facing only; the MVP does not assume dual fills or cross-venue hedge guarantees.",
        ]
        self._log("info", "KalshiScalpxr initialized in paper mode.", "startup")

    def tick(self) -> dict:
        with self._lock:
            next_markets = self.kalshi_adapter.step(self.markets)
            if next_markets is not self.markets:
                self._reconcile_markets(next_markets)
            self._run_strategy()
            self._try_fill_resting_orders()
            return self._snapshot_locked()

    def snapshot(self) -> dict:
        with self._lock:
            return self._snapshot_locked()

    def shutdown(self) -> None:
        self.kalshi_adapter.close()

    def _snapshot_locked(self) -> dict:
        market_rows = [market.to_dict() for market in self.markets.values()]
        focus_ticker = self.strategy.focus_ticker if self.strategy.focus_ticker in self.markets else market_rows[0]["ticker"]
        focus_market = self.markets[focus_ticker].to_dict()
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
        adapter_statuses = [self.kalshi_adapter.status(), self.secondary_adapter.status()]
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
                "adapterStatuses": adapter_statuses,
                "operatorNotes": self.operator_notes,
            },
            "arb": self.arb_planner.snapshot(),
            "diagnostics": {
                "strategy": self._strategy_diagnostics_locked(),
                "risk": self._risk_diagnostics_locked(gross, realized),
            },
            "focusMarket": focus_market,
            "markets": market_rows,
            "positions": positions,
            "openOrders": open_orders,
            "fills": recent_fills,
            "logs": recent_logs,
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
            self.markets = self.kalshi_adapter.bootstrap_markets()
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
            refreshed = self.kalshi_adapter.force_refresh(self.markets)
            if refreshed is not None and refreshed is not self.markets:
                self._reconcile_markets(refreshed)
                self._log("info", f"Manually refreshed {len(self.markets)} Kalshi markets.", "markets")
            else:
                self._log("warn", "Manual market refresh did not return a new live snapshot.", "markets")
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
        edge_cents = (market.model_yes - ((market.bid_yes + market.ask_yes) / 2)) * 100
        target = self.strategy.profit_target_cents
        threshold = self.strategy.edge_threshold_cents
        if position.quantity == 0:
            if edge_cents >= threshold:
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

        current_mid = (market.bid_yes + market.ask_yes) / 2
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
        now_ts = utc_now().timestamp()
        last_action = self.last_strategy_action.get(focus_ticker, 0.0)
        cooldown_remaining = max(0, round(self.strategy.cooldown_seconds - (now_ts - last_action)))
        resting_count = len([order for order in self.orders if order.status == "resting"])
        edge_cents = (market.model_yes - ((market.bid_yes + market.ask_yes) / 2)) * 100
        current_mid = (market.bid_yes + market.ask_yes) / 2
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
