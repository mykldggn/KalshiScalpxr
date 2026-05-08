from __future__ import annotations

import math
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol

from .models import Market, clamp, now_iso


FEATURE_NAMES = [
    "bid_yes",
    "ask_yes",
    "mid_yes",
    "last_yes",
    "model_yes",
    "spread_cents",
    "edge_cents",
    "momentum",
    "volatility",
    "liquidity_log",
    "volume_log",
    "hours_to_close",
    "priority_score",
    "bucket_0_6h",
    "bucket_6_24h",
    "bucket_24_48h",
    "bucket_2_7d",
    "bucket_far",
]


@dataclass
class ProbabilityEstimate:
    probability: float
    source: str
    confidence: float
    notes: str


class ProbabilityModel(Protocol):
    def estimate(self, market: Market) -> ProbabilityEstimate:
        raise NotImplementedError

    def status(self) -> dict:
        raise NotImplementedError


def _market_feature_map(market: Market) -> dict[str, float]:
    mid_yes = (market.bid_yes + market.ask_yes) / 2
    spread_cents = (market.ask_yes - market.bid_yes) * 100
    hours_to_close = market.hours_to_close if market.hours_to_close is not None else 9999.0
    bucket = market.resolution_bucket
    return {
        "bid_yes": market.bid_yes,
        "ask_yes": market.ask_yes,
        "mid_yes": mid_yes,
        "last_yes": market.last_yes,
        "model_yes": market.model_yes,
        "spread_cents": spread_cents,
        "edge_cents": (market.model_yes - mid_yes) * 100,
        "momentum": market.momentum,
        "volatility": market.volatility,
        "liquidity_log": math.log1p(max(0, market.liquidity)),
        "volume_log": math.log1p(max(0, market.volume)),
        "hours_to_close": hours_to_close,
        "priority_score": market.priority_score,
        "bucket_0_6h": 1.0 if bucket == "0-6h" else 0.0,
        "bucket_6_24h": 1.0 if bucket == "6-24h" else 0.0,
        "bucket_24_48h": 1.0 if bucket == "24-48h" else 0.0,
        "bucket_2_7d": 1.0 if bucket == "2-7d" else 0.0,
        "bucket_far": 1.0 if bucket == ">7d" else 0.0,
    }


def _market_type(market: Market) -> str:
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


class HeuristicProbabilityModel:
    def __init__(self, status_notes: Optional[str] = None) -> None:
        self.status_notes = status_notes or (
            "Using built-in probability blend. Configure KALSHI_XGBOOST_MODEL_PATH to load an XGBoost model."
        )

    def estimate(self, market: Market) -> ProbabilityEstimate:
        features = _market_feature_map(market)
        market_type = _market_type(market)
        mid_yes = features["mid_yes"]
        spread_cents = features["spread_cents"]
        type_params = {
            "sports_game": {"model_weight": 0.62, "near_boost": 0.012, "momentum_cap": 0.015, "confidence": 0.06},
            "player_prop": {"model_weight": 0.54, "near_boost": 0.006, "momentum_cap": 0.012, "confidence": -0.02},
            "crypto": {"model_weight": 0.48, "near_boost": 0.0, "momentum_cap": 0.026, "confidence": -0.03},
            "weather": {"model_weight": 0.68, "near_boost": 0.018, "momentum_cap": 0.01, "confidence": 0.04},
            "macro": {"model_weight": 0.58, "near_boost": 0.004, "momentum_cap": 0.008, "confidence": -0.01},
            "general": {"model_weight": 0.6, "near_boost": 0.01, "momentum_cap": 0.014, "confidence": 0.0},
        }
        params = type_params.get(market_type, type_params["general"])
        near_term_boost = params["near_boost"] if features["hours_to_close"] <= 48 else 0.0
        momentum_shift = clamp(market.momentum / 1000, -params["momentum_cap"], params["momentum_cap"])
        spread_drag = min(0.016, max(0.0, spread_cents - 5) / 900)
        liquid_market_pull = min(0.025, math.log1p(max(0, market.volume)) / 420)
        model_weight = clamp(params["model_weight"] - liquid_market_pull, 0.42, 0.72)
        probability = clamp(
            (market.model_yes * model_weight)
            + (mid_yes * (1 - model_weight))
            + momentum_shift
            + near_term_boost
            - spread_drag,
            0.01,
            0.99,
        )
        confidence = clamp(
            0.34
            + min(0.18, math.log1p(max(0, market.volume)) / 60)
            + min(0.14, math.log1p(max(0, market.liquidity)) / 70)
            + max(0.0, 0.16 - spread_cents / 100)
            + (0.08 if features["hours_to_close"] <= 48 else 0.0)
            + params["confidence"],
            0.15,
            0.86,
        )
        return ProbabilityEstimate(
            probability=probability,
            source="heuristic",
            confidence=confidence,
            notes=f"{market_type} heuristic blend of market midpoint, model edge, momentum, spread, liquidity, and time-to-close.",
        )

    def status(self) -> dict:
        return {
            "source": "heuristic",
            "xgboostEnabled": False,
            "crossVenueReady": True,
            "marketTypeAware": True,
            "marketTypes": ["sports_game", "player_prop", "crypto", "weather", "macro", "general"],
            "notes": self.status_notes,
            "arbNotes": "Probability estimates are venue-neutral enough to compare against future Polymarket-style normalized books, but routing remains disabled until a second venue adapter is live.",
        }


class XGBoostProbabilityModel:
    def __init__(self, model_path: str) -> None:
        try:
            import xgboost as xgb
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError(f"xgboost is not installed: {exc}") from exc
        self.model_path = str(Path(model_path).expanduser())
        self.auto_reload = os.getenv("KALSHI_XGBOOST_AUTO_RELOAD", "true").lower() not in {"0", "false", "no"}
        self.reload_check_seconds = max(1, int(os.getenv("KALSHI_XGBOOST_RELOAD_SECONDS", "5")))
        self.last_reload_check = 0.0
        self.model_mtime = 0.0
        self.loaded_at = ""
        self.xgb = xgb
        self.feature_names = FEATURE_NAMES
        self._load_model()

    def _load_model(self) -> None:
        self.model = self.xgb.Booster()
        self.model.load_model(self.model_path)
        self.model_mtime = Path(self.model_path).stat().st_mtime
        self.loaded_at = now_iso()
        self.feature_names = list(self.model.feature_names or FEATURE_NAMES)

    def _reload_if_changed(self) -> None:
        if not self.auto_reload:
            return
        current = time.monotonic()
        if current - self.last_reload_check < self.reload_check_seconds:
            return
        self.last_reload_check = current
        try:
            current_mtime = Path(self.model_path).stat().st_mtime
        except OSError:
            return
        if current_mtime > self.model_mtime:
            self._load_model()

    def estimate(self, market: Market) -> ProbabilityEstimate:
        self._reload_if_changed()
        features = _market_feature_map(market)
        row = [[features.get(name, 0.0) for name in self.feature_names]]
        matrix = self.xgb.DMatrix(row, feature_names=self.feature_names)
        raw_prediction = float(self.model.predict(matrix)[0])
        probability = self._normalize_probability(raw_prediction)
        spread_cents = features["spread_cents"]
        confidence = clamp(0.72 + min(0.08, market.priority_score / 1500) - min(0.16, spread_cents / 180), 0.42, 0.9)
        return ProbabilityEstimate(
            probability=probability,
            source="xgboost",
            confidence=confidence,
            notes=f"XGBoost probability from {self.model_path}.",
        )

    def status(self) -> dict:
        return {
            "source": "xgboost",
            "xgboostEnabled": True,
            "modelPath": self.model_path,
            "featureCount": len(self.feature_names),
            "featureNames": self.feature_names,
            "autoReload": self.auto_reload,
            "reloadCheckSeconds": self.reload_check_seconds,
            "lastLoadedAt": self.loaded_at,
            "crossVenueReady": True,
        }

    def _normalize_probability(self, value: float) -> float:
        if 0.0 <= value <= 1.0:
            return clamp(value, 0.01, 0.99)
        return clamp(1 / (1 + math.exp(-value)), 0.01, 0.99)


def build_probability_model() -> ProbabilityModel:
    enabled = os.getenv("KALSHI_ENABLE_XGBOOST", "true").lower() not in {"0", "false", "no"}
    model_path = os.getenv("KALSHI_XGBOOST_MODEL_PATH", "").strip()
    if not enabled:
        return HeuristicProbabilityModel("XGBoost disabled by KALSHI_ENABLE_XGBOOST. Using built-in probability blend.")
    if not model_path:
        return HeuristicProbabilityModel()
    if not Path(model_path).expanduser().exists():
        return HeuristicProbabilityModel(f"XGBoost model path was not found: {model_path}. Using built-in probability blend.")
    try:
        return XGBoostProbabilityModel(model_path)
    except Exception as exc:  # pragma: no cover - exact XGBoost failures vary by environment
        return HeuristicProbabilityModel(f"XGBoost model could not be loaded: {exc}. Using built-in probability blend.")
