from __future__ import annotations

import json
import math
import os
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import Market, clamp, now_iso


def _normalize_text(value: str) -> str:
    return " ".join("".join(character.lower() if character.isalnum() else " " for character in value).split())


def _tokens(value: str) -> set[str]:
    stopwords = {"at", "vs", "the", "will", "winner", "win", "game", "yes", "no"}
    return {token for token in _normalize_text(value).split() if len(token) > 1 and token not in stopwords}


def _team_similarity(left: str, right: str) -> float:
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _seconds_left(period: int, clock_seconds: float, periods: int = 4, period_seconds: int = 720) -> float:
    completed = max(0, min(periods, period - 1)) * period_seconds
    elapsed_current = period_seconds - max(0.0, min(period_seconds, clock_seconds))
    total_seconds = periods * period_seconds
    return max(0.0, total_seconds - completed - elapsed_current)


LIVE_MATCHUP_LEAGUES = {"NBA", "WNBA", "NHL", "MLB"}


def _league_clock_config(league: str) -> tuple[int, int]:
    league_name = league.upper()
    if league_name in {"NBA", "WNBA"}:
        return 4, 720
    if league_name == "NCAAB":
        return 2, 1200
    if league_name == "NHL":
        return 3, 1200
    if league_name == "MLB":
        return 9, 540
    return 4, 900


def _clean_team_name(value: str) -> str:
    cleaned = re.sub(r"^\s*Game\s+\d+\s*:\s*", "", value or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(Winner|Moneyline|Total Runs|Total Goals|Total Points)\??\s*$", "", cleaned, flags=re.IGNORECASE)
    return " ".join(cleaned.replace("?", " ").split())


def _is_winner_market(market: Market) -> bool:
    ticker_root = (market.ticker or "").split("-")[0].upper()
    if ticker_root in {"KXNBAGAME", "KXNHLGAME", "KXMLBGAME"}:
        return True
    text = " ".join([market.title, market.matchup]).lower()
    return "winner" in text and "total" not in text


@dataclass
class LiveGameState:
    provider: str
    game_id: str
    sport: str
    league: str
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    period: int
    clock_seconds: float
    status: str
    possession: str = ""
    pregame_spread_home: float = 0.0
    source_confidence: float = 0.5
    updated_at: str = ""

    def __post_init__(self) -> None:
        if not self.updated_at:
            self.updated_at = now_iso()

    def matchup_key(self) -> str:
        return _normalize_text(f"{self.away_team} {self.home_team} {self.league}")

    def seconds_remaining(self) -> float:
        periods, period_seconds = _league_clock_config(self.league)
        return _seconds_left(self.period, self.clock_seconds, periods=periods, period_seconds=period_seconds)

    def home_margin(self) -> int:
        return self.home_score - self.away_score

    def home_win_probability(self) -> float:
        seconds_left = max(1.0, self.seconds_remaining())
        periods, period_seconds = _league_clock_config(self.league)
        total_seconds = max(1, periods * period_seconds)
        game_progress = clamp(1 - seconds_left / total_seconds, 0.0, 1.0)
        league_name = self.league.upper()
        if league_name == "MLB":
            margin_weight = 0.23 + 0.55 * game_progress
            pregame_weight = 0.04 * max(0.15, 1 - game_progress)
        elif league_name == "NHL":
            margin_weight = 0.3 + 0.55 * game_progress
            pregame_weight = 0.05 * max(0.15, 1 - game_progress)
        else:
            margin_weight = 0.16 + 0.34 * game_progress
            pregame_weight = 0.055 * max(0.15, 1 - game_progress)
        possession_edge = 0.018 if _team_similarity(self.possession, self.home_team) >= 0.45 else 0.0
        possession_edge -= 0.018 if _team_similarity(self.possession, self.away_team) >= 0.45 else 0.0
        logit = self.home_margin() * margin_weight - self.pregame_spread_home * pregame_weight + possession_edge
        return clamp(1 / (1 + math.exp(-logit)), 0.01, 0.99)

    def target_probability(self, market: Market) -> tuple[float, str]:
        outcome_text = " ".join([market.outcome, market.score])
        broader_text = " ".join([market.title, market.matchup])
        home_score = max(
            _team_similarity(outcome_text, self.home_team) * 1.6,
            _team_similarity(broader_text, self.home_team),
        )
        away_score = max(
            _team_similarity(outcome_text, self.away_team) * 1.6,
            _team_similarity(broader_text, self.away_team),
        )
        home_probability = self.home_win_probability()
        if home_score >= away_score and home_score >= 0.08:
            return home_probability, self.home_team
        if away_score > home_score and away_score >= 0.08:
            return 1 - home_probability, self.away_team
        return home_probability, self.home_team

    def to_dict(self) -> dict:
        return {
            "provider": self.provider,
            "gameId": self.game_id,
            "sport": self.sport,
            "league": self.league,
            "homeTeam": self.home_team,
            "awayTeam": self.away_team,
            "homeScore": self.home_score,
            "awayScore": self.away_score,
            "period": self.period,
            "clockSeconds": round(self.clock_seconds, 1),
            "secondsRemaining": round(self.seconds_remaining(), 1),
            "status": self.status,
            "possession": self.possession,
            "pregameSpreadHome": self.pregame_spread_home,
            "homeWinProbability": round(self.home_win_probability(), 4),
            "sourceConfidence": round(self.source_confidence, 2),
            "updatedAt": self.updated_at,
        }


@dataclass
class LiveScalpSignal:
    has_live_game: bool
    game: LiveGameState | None
    fair_probability: float
    base_probability: float
    raw_edge_cents: float
    required_edge_cents: float
    capture_cents: float
    side: str
    action: str
    label: str
    tone: str
    reason: str
    target_profit_cents: float
    stop_loss_cents: float
    source: str
    matched_team: str = ""

    def to_dict(self) -> dict:
        return {
            "hasLiveGame": self.has_live_game,
            "game": self.game.to_dict() if self.game else None,
            "fairProbability": round(self.fair_probability, 4),
            "baseProbability": round(self.base_probability, 4),
            "rawEdgeCents": round(self.raw_edge_cents, 2),
            "requiredEdgeCents": round(self.required_edge_cents, 2),
            "captureCents": round(self.capture_cents, 2),
            "side": self.side,
            "action": self.action,
            "label": self.label,
            "tone": self.tone,
            "reason": self.reason,
            "targetProfitCents": round(self.target_profit_cents, 2),
            "stopLossCents": round(self.stop_loss_cents, 2),
            "source": self.source,
            "matchedTeam": self.matched_team,
        }


class SyntheticLiveGameAdapter:
    key = "synthetic_live_game"
    label = "Synthetic Live Game"

    def __init__(self, seed: int = 18) -> None:
        self.random = random.Random(seed)
        self.states: dict[str, LiveGameState] = {}
        self.last_sync_at = ""

    def step(self, markets: Iterable[Market]) -> list[LiveGameState]:
        states: dict[str, LiveGameState] = {}
        tick = int(time.time() // 12)
        for market in markets:
            league_name = market.league.upper()
            if market.venue_key != "kalshi" or league_name not in LIVE_MATCHUP_LEAGUES:
                continue
            if not _is_winner_market(market):
                continue
            if market.hours_to_close is not None and market.hours_to_close > 8:
                continue
            teams = self._teams_from_market(market)
            if not teams:
                continue
            away_team, home_team = teams
            seed_value = sum(ord(character) for character in market.ticker) + tick
            wave = math.sin(seed_value / 3.7)
            periods, period_seconds = _league_clock_config(league_name)
            home_margin = int(round(wave * (4 if league_name in {"MLB", "NHL"} else 13)))
            period = max(1, min(periods, periods - int(max(0.0, market.hours_to_close or 0.0) // 0.75)))
            clock_seconds = max(0.0, ((market.hours_to_close or 0.25) * 3600) % period_seconds)
            base_total = self._base_score(league_name, period, wave)
            home_score = max(0, base_total + max(home_margin, 0))
            away_score = max(0, base_total + max(-home_margin, 0))
            game_id = f"SYN-{market.arb_group or market.ticker}"
            states[game_id] = LiveGameState(
                provider=self.label,
                game_id=game_id,
                sport=market.sport,
                league=market.league,
                home_team=home_team,
                away_team=away_team,
                home_score=home_score,
                away_score=away_score,
                period=period,
                clock_seconds=clock_seconds,
                status="LIVE",
                possession=home_team if seed_value % 2 == 0 else away_team,
                pregame_spread_home=0.0,
                source_confidence=0.46,
            )
        self.states = states
        self.last_sync_at = now_iso()
        return list(states.values())

    def _base_score(self, league_name: str, period: int, wave: float) -> int:
        if league_name == "MLB":
            return max(0, int(period * 0.7 + abs(wave) * 2))
        if league_name == "NHL":
            return max(0, int(period * 0.75 + abs(wave) * 1.5))
        return 76 + period * 11 + int(abs(wave) * 8)

    def _teams_from_market(self, market: Market) -> tuple[str, str] | None:
        matchup = market.matchup or market.title
        if " at " in matchup:
            away, home = matchup.split(" at ", 1)
            return _clean_team_name(away), _clean_team_name(home)
        if " vs " in matchup:
            left, right = matchup.split(" vs ", 1)
            return _clean_team_name(left), _clean_team_name(right)
        if " v " in matchup:
            left, right = matchup.split(" v ", 1)
            return _clean_team_name(left), _clean_team_name(right)
        return None

    def status(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "state": "paper_sim",
            "gameCount": len(self.states),
            "lastSyncAt": self.last_sync_at,
            "notes": [
                "Synthetic live-game states are enabled for paper testing until a live data API key is configured.",
            ],
        }


class SportsDataIOLiveGameAdapter:
    key = "sportsdataio_nba"
    label = "SportsDataIO NBA"

    def __init__(self) -> None:
        self.api_key = os.getenv("SPORTSDATAIO_NBA_KEY", "").strip()
        self.base_url = os.getenv("SPORTSDATAIO_NBA_BASE_URL", "https://api.sportsdata.io/v3/nba").rstrip("/")
        self.refresh_interval_seconds = max(5, int(os.getenv("SPORTSDATAIO_REFRESH_SECONDS", "12")))
        self.enabled = bool(self.api_key) and os.getenv("SPORTSDATAIO_ENABLE", "true").lower() not in {"0", "false", "no"}
        self.last_sync_monotonic = 0.0
        self.last_sync_at = ""
        self.last_error = ""
        self.states: dict[str, LiveGameState] = {}

    def step(self) -> list[LiveGameState] | None:
        if not self.enabled:
            return None
        current = time.monotonic()
        if self.last_sync_monotonic and current - self.last_sync_monotonic < self.refresh_interval_seconds:
            return list(self.states.values())
        self.last_sync_monotonic = current
        try:
            states = self._fetch_states()
        except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
            self.last_error = str(exc)
            return None
        self.states = {state.game_id: state for state in states}
        self.last_sync_at = now_iso()
        self.last_error = ""
        return states

    def _fetch_states(self) -> list[LiveGameState]:
        params = {"key": self.api_key}
        url = f"{self.base_url}/scores/json/GamesByDate/{datetime.now(timezone.utc).strftime('%Y-%b-%d')}?{urlencode(params)}"
        request = Request(url, headers={"Accept": "application/json"})
        with urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
        states = []
        for row in payload if isinstance(payload, list) else []:
            status = str(row.get("Status") or row.get("StatusDetail") or "")
            if "progress" not in status.lower() and status.lower() not in {"inprogress", "live"}:
                continue
            states.append(
                LiveGameState(
                    provider=self.label,
                    game_id=str(row.get("GameID") or row.get("GlobalGameID") or ""),
                    sport="Basketball",
                    league="NBA",
                    home_team=str(row.get("HomeTeam") or row.get("HomeTeamName") or ""),
                    away_team=str(row.get("AwayTeam") or row.get("AwayTeamName") or ""),
                    home_score=int(row.get("HomeTeamScore") or row.get("HomeScore") or 0),
                    away_score=int(row.get("AwayTeamScore") or row.get("AwayScore") or 0),
                    period=int(row.get("Quarter") or row.get("Period") or 1),
                    clock_seconds=float(row.get("TimeRemainingSeconds") or 0.0),
                    status="LIVE",
                    possession=str(row.get("Possession") or ""),
                    pregame_spread_home=float(row.get("PointSpread") or 0.0),
                    source_confidence=0.78,
                )
            )
        return [state for state in states if state.game_id and state.home_team and state.away_team]

    def status(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "state": "live" if self.enabled and self.states else "configured" if self.enabled else "not_configured",
            "gameCount": len(self.states),
            "lastSyncAt": self.last_sync_at,
            "lastError": self.last_error,
            "notes": [
                "Configure SPORTSDATAIO_NBA_KEY for real NBA game-state polling.",
                "SportsDataIO is used only as game-state input; exchange execution remains separate.",
            ],
        }


class SportradarLiveGameAdapter:
    key = "sportradar_nba"
    label = "Sportradar NBA"

    def __init__(self) -> None:
        self.api_key = os.getenv("SPORTRADAR_NBA_KEY", "").strip()
        self.enabled = bool(self.api_key) and os.getenv("SPORTRADAR_ENABLE", "false").lower() not in {"0", "false", "no"}

    def status(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "state": "configured" if self.enabled else "not_configured",
            "gameCount": 0,
            "lastSyncAt": "",
            "notes": [
                "Sportradar NBA is scaffolded as a second confidence source. Add SPORTRADAR_NBA_KEY and endpoint mapping before enabling polling.",
            ],
        }


class LiveGameHub:
    def __init__(self) -> None:
        self.enabled = os.getenv("LIVE_GAME_ENABLE", "true").lower() not in {"0", "false", "no"}
        self.synthetic_enabled = os.getenv("LIVE_GAME_SYNTHETIC", "true").lower() not in {"0", "false", "no"}
        self.synthetic = SyntheticLiveGameAdapter()
        self.sportsdataio = SportsDataIOLiveGameAdapter()
        self.sportradar = SportradarLiveGameAdapter()
        self.games: list[LiveGameState] = []
        self.last_source = "disabled"

    def step(self, markets: Iterable[Market]) -> list[LiveGameState]:
        if not self.enabled:
            self.games = []
            self.last_source = "disabled"
            return []
        states = self.sportsdataio.step()
        if states:
            self.games = states
            self.last_source = self.sportsdataio.key
            return self.games
        if self.synthetic_enabled:
            self.games = self.synthetic.step(markets)
            self.last_source = self.synthetic.key
            return self.games
        self.games = []
        self.last_source = "no_provider"
        return []

    def match_market(self, market: Market) -> LiveGameState | None:
        if market.league.upper() not in LIVE_MATCHUP_LEAGUES:
            return None
        if not _is_winner_market(market):
            return None
        text = " ".join([market.matchup, market.title, market.outcome, market.score, market.league])
        best_state = None
        best_score = 0.0
        for state in self.games:
            if state.league.upper() != market.league.upper():
                continue
            score = max(
                _team_similarity(text, f"{state.away_team} {state.home_team}"),
                _team_similarity(text, f"{state.home_team} {state.away_team}"),
            )
            if score > best_score:
                best_score = score
                best_state = state
        return best_state if best_score >= 0.12 else None

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "source": self.last_source,
            "gameCount": len(self.games),
            "games": [game.to_dict() for game in self.games[:12]],
            "providers": [
                self.sportsdataio.status(),
                self.sportradar.status(),
                self.synthetic.status(),
            ],
        }


class LiveScalpModel:
    def __init__(self) -> None:
        self.min_raw_edge_cents = float(os.getenv("LIVE_SCALP_MIN_RAW_EDGE_CENTS", "5.0"))
        self.min_capture_cents = float(os.getenv("LIVE_SCALP_MIN_CAPTURE_CENTS", "2.0"))
        self.take_profit_cents = float(os.getenv("LIVE_SCALP_TAKE_PROFIT_CENTS", "3.0"))
        self.stop_loss_cents = float(os.getenv("LIVE_SCALP_STOP_LOSS_CENTS", "2.5"))
        self.model_error_buffer_cents = float(os.getenv("LIVE_SCALP_MODEL_ERROR_BUFFER_CENTS", "1.5"))
        self.latency_buffer_cents = float(os.getenv("LIVE_SCALP_LATENCY_BUFFER_CENTS", "0.8"))
        self.fee_buffer_cents = float(os.getenv("LIVE_SCALP_FEE_BUFFER_CENTS", "0.6"))
        self.max_spread_cents = float(os.getenv("LIVE_SCALP_MAX_SPREAD_CENTS", "8.0"))

    def analyze(self, market: Market, base_probability: float, game: LiveGameState | None) -> LiveScalpSignal:
        mid_yes = (market.bid_yes + market.ask_yes) / 2
        spread_cents = (market.ask_yes - market.bid_yes) * 100
        slippage_buffer = max(0.3, spread_cents * 0.35 + max(0.0, 500 - market.liquidity) / 800)
        required_edge = spread_cents + slippage_buffer + self.fee_buffer_cents + self.latency_buffer_cents + self.model_error_buffer_cents
        matched_team = ""
        if game:
            game_probability, matched_team = game.target_probability(market)
            periods, period_seconds = _league_clock_config(game.league)
            progress = 1 - game.seconds_remaining() / max(1, periods * period_seconds)
            live_weight = clamp(0.58 + progress * 0.28, 0.58, 0.86) * game.source_confidence
            fair_probability = clamp(game_probability * live_weight + base_probability * (1 - live_weight), 0.01, 0.99)
            source = f"{game.provider} + model"
        else:
            fair_probability = base_probability
            source = "model_only"
        raw_edge = (fair_probability - mid_yes) * 100
        side = "yes" if raw_edge >= 0 else "no"
        capture = abs(raw_edge) - required_edge
        if not game:
            label = "No live game"
            tone = "quiet"
            reason = "Waiting for a matching live game-state feed before treating this as a scalp."
        elif spread_cents > self.max_spread_cents:
            label = "Spread too wide"
            tone = "caution"
            reason = f"Raw edge is {abs(raw_edge):.1f}c, but spread is {spread_cents:.1f}c."
        elif abs(raw_edge) >= self.min_raw_edge_cents and capture >= self.min_capture_cents:
            label = "Scalp entry"
            tone = "ready"
            reason = f"Raw edge {abs(raw_edge):.1f}c clears required {required_edge:.1f}c by {capture:.1f}c."
        elif abs(raw_edge) >= self.min_raw_edge_cents:
            label = "Edge, not enough capture"
            tone = "watch"
            reason = f"Raw edge exists, but after spread/slippage/fees only {capture:.1f}c remains."
        else:
            label = "Wait"
            tone = "quiet"
            reason = f"Raw edge {abs(raw_edge):.1f}c is below the {self.min_raw_edge_cents:.1f}c scalp threshold."
        return LiveScalpSignal(
            has_live_game=game is not None,
            game=game,
            fair_probability=fair_probability,
            base_probability=base_probability,
            raw_edge_cents=raw_edge,
            required_edge_cents=required_edge,
            capture_cents=capture,
            side=side,
            action="buy",
            label=label,
            tone=tone,
            reason=reason,
            target_profit_cents=self.take_profit_cents,
            stop_loss_cents=self.stop_loss_cents,
            source=source,
            matched_team=matched_team,
        )
