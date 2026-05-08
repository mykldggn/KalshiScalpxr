from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import uuid4


Mode = Literal["paper", "live_scaffold"]
OrderSide = Literal["yes", "no"]
OrderAction = Literal["buy", "sell"]
OrderStatus = Literal["resting", "filled", "canceled", "rejected"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass
class StrategyConfig:
    enabled: bool = False
    focus_ticker: str = "NBA-LAL-GSW-WIN"
    order_size: int = 3
    edge_threshold_cents: float = 3.0
    profit_target_cents: float = 2.0
    cooldown_seconds: int = 8
    max_open_orders: int = 8


@dataclass
class RiskSettings:
    max_position_per_market: int = 20
    max_gross_exposure: float = 225.0
    max_daily_loss: float = 80.0
    kill_switch: bool = False


@dataclass
class Market:
    exchange: str
    ticker: str
    title: str
    sport: str
    league: str
    matchup: str
    status: str
    score: str
    clock: str
    venue: str
    fair_yes: float
    model_yes: float
    bid_yes: float
    ask_yes: float
    last_yes: float
    volatility: float
    liquidity: int
    volume: int
    edge_yes: float
    momentum: float
    regime: str
    notes: str
    close_time: str = ""
    hours_to_close: Optional[float] = None
    resolution_bucket: str = "unknown"
    priority_score: float = 0.0
    canonical_id: str = ""
    outcome: str = ""
    venue_key: str = "kalshi"
    volume_24h: int = 0
    arb_group: str = ""
    updated_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict:
        mid_yes = round((self.bid_yes + self.ask_yes) / 2, 4)
        return {
            "exchange": self.exchange,
            "ticker": self.ticker,
            "title": self.title,
            "sport": self.sport,
            "league": self.league,
            "matchup": self.matchup,
            "status": self.status,
            "score": self.score,
            "outcome": self.outcome or self.score,
            "clock": self.clock,
            "venue": self.venue,
            "venueKey": self.venue_key,
            "fairYes": round(self.fair_yes, 4),
            "modelYes": round(self.model_yes, 4),
            "bidYes": round(self.bid_yes, 4),
            "askYes": round(self.ask_yes, 4),
            "bidNo": round(1 - self.ask_yes, 4),
            "askNo": round(1 - self.bid_yes, 4),
            "midYes": mid_yes,
            "midNo": round(1 - mid_yes, 4),
            "lastYes": round(self.last_yes, 4),
            "edgeYesCents": round(self.edge_yes * 100, 2),
            "spreadCents": round((self.ask_yes - self.bid_yes) * 100, 2),
            "momentum": round(self.momentum, 2),
            "volatility": round(self.volatility, 3),
            "liquidity": self.liquidity,
            "volume": self.volume,
            "volume24h": self.volume_24h,
            "regime": self.regime,
            "notes": self.notes,
            "closeTime": self.close_time,
            "hoursToClose": None if self.hours_to_close is None else round(self.hours_to_close, 2),
            "resolutionBucket": self.resolution_bucket,
            "priorityScore": round(self.priority_score, 2),
            "canonicalId": self.canonical_id,
            "arbGroup": self.arb_group,
            "updatedAt": self.updated_at,
        }


@dataclass
class Order:
    ticker: str
    side: OrderSide
    action: OrderAction
    price: float
    quantity: int
    source: str = "manual"
    post_only: bool = False
    order_id: str = field(default_factory=lambda: uuid4().hex[:12])
    status: OrderStatus = "resting"
    filled_quantity: int = 0
    avg_fill_price: Optional[float] = None
    reason: str = ""
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)

    def open_quantity(self) -> int:
        return max(0, self.quantity - self.filled_quantity)

    def to_dict(self) -> dict:
        return {
            "orderId": self.order_id,
            "ticker": self.ticker,
            "side": self.side,
            "action": self.action,
            "price": round(self.price, 4),
            "quantity": self.quantity,
            "filledQuantity": self.filled_quantity,
            "openQuantity": self.open_quantity(),
            "status": self.status,
            "source": self.source,
            "postOnly": self.post_only,
            "avgFillPrice": None if self.avg_fill_price is None else round(self.avg_fill_price, 4),
            "reason": self.reason,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }


@dataclass
class Fill:
    order_id: str
    ticker: str
    side: OrderSide
    action: OrderAction
    quantity: int
    price: float
    source: str
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict:
        return {
            "orderId": self.order_id,
            "ticker": self.ticker,
            "side": self.side,
            "action": self.action,
            "quantity": self.quantity,
            "price": round(self.price, 4),
            "source": self.source,
            "createdAt": self.created_at,
        }


@dataclass
class Position:
    ticker: str
    title: str
    quantity: int = 0
    avg_yes_price: float = 0.0
    realized_pnl: float = 0.0

    def mark(self, current_yes: float) -> float:
        if self.quantity == 0:
            return 0.0
        return round(self.quantity * (current_yes - self.avg_yes_price), 4)

    def gross_notional(self) -> float:
        return round(abs(self.quantity) * max(self.avg_yes_price, 0.01), 4)

    def directional_label(self) -> str:
        if self.quantity > 0:
            return "Long YES"
        if self.quantity < 0:
            return "Long NO"
        return "Flat"

    def to_dict(self, current_yes: float) -> dict:
        return {
            "ticker": self.ticker,
            "title": self.title,
            "quantity": self.quantity,
            "avgYesPrice": round(self.avg_yes_price, 4),
            "direction": self.directional_label(),
            "realizedPnl": round(self.realized_pnl, 2),
            "unrealizedPnl": round(self.mark(current_yes), 2),
            "grossNotional": round(abs(self.quantity) * current_yes, 2),
        }


@dataclass
class ActivityLog:
    level: str
    message: str
    context: str = ""
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "message": self.message,
            "context": self.context,
            "createdAt": self.created_at,
        }
