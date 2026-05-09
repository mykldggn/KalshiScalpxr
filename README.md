# KalshiScalpxr

KalshiScalpxr is a Kalshi-first prediction-market workstation built for paper scalping now and cross-exchange research later.

It is designed to feel like an operator desk rather than a script:

- current open Kalshi markets in a normalized YES/NO format
- read-only Polymarket Gamma markets in the same normalized format
- configurable paper strategy loop and manual ticket
- live watchlist, focus panel, order state, fills, and logs
- clean adapter boundaries so additional venues can plug in later without rewriting the UI

The goal is to let you iterate on market selection, execution logic, cross-venue comparison, and risk controls in one place before you decide how far to push live routing.

## Feature Highlights

- **Present market discovery:** pulls current open Kalshi markets from the public REST API, including broad open-market pagination plus configured priority series
- **Polymarket discovery:** polls active public Gamma markets as a read-only second venue for comparison and arb mapping
- **Near-term priority:** ranks markets resolving in the next 0-48 hours above long-dated contracts, while still accounting for spread, liquidity, and volume
- **Paper execution lane:** strategy and manual orders stay simulated even when market data is live
- **Active bet tracking:** live paper positions, working orders, target progress, and take-profit timing
- **Quant timing layer:** probability/EV suggestions with an optional XGBoost model hook
- **Market terminal:** filter and sort games by venue, league, status, signal, close time, volume, spread, and duplicate-event mapping
- **Beginner/advanced modes:** keep the main desk approachable while preserving deeper controls, activity, and diagnostic panels
- **Live game overlay:** maps supported in-game markets to live/synthetic game state and calculates capture-aware scalp signals
- **Market intelligence panels:** show source stack, cross-venue comparison, consensus gaps, liquidity depth, and arb-readiness context
- **Venue-aware duplicate controls:** only Kalshi + Polymarket pairs are treated as actionable duplicate arb candidates; reference odds stay read-only
- **Polymarket-aware terminal:** includes Polymarket-only, Kalshi-only, and Kalshi + Polymarket filters, venue badges, and venue-switch cards
- **Manual refresh:** force a market refresh from the watchlist header when you want a new open-contract sweep
- **Signal and risk monitor:** shows the current strategy signal, cooldown, target progress, and risk-limit usage
- **Optional real-time upgrade:** authenticated Kalshi ticker WebSocket can tighten the feed beyond REST polling
- **Future arb-ready shape:** normalized canonical IDs, venue metadata, and the second-venue arb planner stay visible in the architecture from day one

## Feed Modes

KalshiScalpxr can run in three practical data states:

1. **Synthetic fallback**
   - shown when live market discovery is unavailable
   - keeps the UI usable and the paper engine testable
2. **Live open markets**
   - current open contracts loaded from Kalshi's public REST endpoints and, when enabled, Polymarket Gamma
   - best default mode if you want present market options without credentials
3. **Live WebSocket assisted**
   - same live market list, but with authenticated ticker updates layered on top
   - requires a Kalshi API key ID and private key

The MVP is intentionally opinionated:

- execution is **Kalshi-first**
- trading is **paper-only**
- live trading is represented as a **scaffold**, not an enabled feature
- Polymarket is **read-only market data** for discovery and comparison
- cross-exchange arbitrage is visible as **scanner/intelligence**, not live routing

That keeps the first version useful and safe while preserving the architecture needed for a second venue later.

## Polymarket Additions

The current branch includes a Polymarket-focused comparison layer:

- `PolymarketGammaAdapter` polls the public Gamma API for active, open markets and normalizes them into the same `Market` shape used by Kalshi.
- Kalshi and Polymarket contracts are grouped by canonical IDs first, then conservative fuzzy event/outcome matching when wording differs.
- The terminal exposes venue filters for **Kalshi**, **Polymarket**, **Both Venues**, **Kalshi only**, and **Polymarket only**.
- Duplicate-market mode can be narrowed to **Kalshi + Polymarket Only**, so reference odds and sportsbook consensus are not treated as hedgeable duplicates.
- Venue-switch cards let you jump between mapped Kalshi and Polymarket versions of the same event/outcome.
- The arb map reports mapped pairs, missing venues, best bid/ask venue, synthetic edge, net edge after fee/slippage buffers, and the next routing gate.

Polymarket is intentionally wired as read-only. The app does not submit Polymarket orders, does not assume dual fills, and does not treat sportsbook/reference odds as executable arb venues.

## What it does

- Polls current open Kalshi markets through the public REST API and streams the normalized watchlist through a FastAPI backend and WebSocket channel
- Polls active Polymarket Gamma markets as a read-only comparison venue and merges them into the same terminal feed
- Prioritizes the live watchlist by resolution window so 24-48 hour markets surface ahead of long-dated, high-volume contracts
- Merges broad open-market pages with configured priority series, defaulting to sports, crypto, weather, and macro tickers so important contracts are not buried behind Kalshi's general feed order
- Generates scalping timing suggestions from event probability, model probability, passive/cross EV, spread, and time-to-close
- Groups related markets into a terminal view with quick presets for both-venue maps, Polymarket-only views, live ending games, high volume, tight spreads, and best edge
- Uses live game-state adapters and a capture-aware model to explain why an in-game market is or is not scalp-ready
- Separates execution venues from reference data so sportsbook consensus can inform a signal without being mistaken for a hedgeable market
- Can load an XGBoost probability model from `KALSHI_XGBOOST_MODEL_PATH`, with a built-in heuristic fallback when no model is configured
- Optionally upgrades to authenticated Kalshi ticker WebSocket updates when API credentials are configured
- Normalizes YES / NO order logic so the system can support multi-venue comparison later
- Emits canonical market IDs and arb-readiness scores so Kalshi, Polymarket, and future adapters can publish comparable books into the same normalized shape
- Runs a simple paper scalping loop with configurable:
  - focus ticker
  - order size
  - edge threshold
  - profit target
  - cooldown
  - max resting orders
- Supports manual operator orders, open-order cancellation, risk controls, reset, and emergency stop
- Includes resting-order exposure in risk gates so pending paper orders count before another order is accepted
- Keeps the future venue-adapter / arb-planner architecture available in backend snapshots
- Falls back to a synthetic sports slate if public market discovery is unavailable

## Architecture

The project is shaped to fit this plan:

1. If you are U.S.-based, build around **Kalshi first**
2. Keep Polymarket as a **read-only comparison venue** until you intentionally add routing
3. Treat **cross-exchange arb** as scanner/intelligence first, not MVP execution scope

### Current modules

- `app/adapters.py`
  - `KalshiPaperAdapter`: active execution + market-data path for MVP
  - `PolymarketGammaAdapter`: read-only public Gamma market scanner
  - `SecondaryVenueScaffoldAdapter`: dormant future-venue boundary
- `app/arb.py`
  - `CrossVenueArbPlanner`: Kalshi + Polymarket comparison layer, currently non-executing
- `app/engine.py`
  - orchestration, paper order handling, strategy loop, positions, fills, risk logic
- `app/live_games.py`
  - live/synthetic game-state adapters and capture-aware in-game scalp model
- `app/main.py`
  - FastAPI app, REST controls, and WebSocket snapshot stream
- `app/market_intel.py`
  - source-stack, consensus, venue-depth, and cross-venue comparison helpers
- `app/quant.py`
  - probability model interface, heuristic fallback, and optional XGBoost loading

## Operator Workflow

The default screen opens on the **Market Terminal**. Start broad, then narrow:

1. Use the top market tabs or terminal filters to focus on sports, crypto, finance, near-term markets, open positions, or arb-mapped contracts.
2. Use quick filters such as **Both Venues**, **Live Ending**, **Next 24h**, and **Best Edge** to find markets worth inspecting.
3. Select a game/event to inspect all related contracts in one place, including venue coverage, spread, liquidity, and signal state.
4. Check the focus panel, source stack, and live scalp card before placing a simulated manual order or enabling the paper strategy loop.
5. Track working orders, active positions, fills, logs, risk usage, and emergency stop state from the same desk.

The **Beginner** mode keeps the surface compact. **Advanced** mode exposes the deeper market-watch, controls, and activity panels used for diagnostics.

## Why this shape matters

This keeps you from hard-coding a one-off Kalshi bot that becomes painful to extend later.

When you expand venue coverage, you should be able to:

- ingest each venue into the same normalized market model
- compare equivalent contracts in the arb planner
- keep execution routing and hedge logic behind venue-specific adapters

without rewriting the operator UI or strategy-control layer.

## Project structure

```text
KalshiScalpxr/
├── app/
│   ├── __init__.py
│   ├── adapters.py
│   ├── arb.py
│   ├── engine.py
│   ├── live_games.py
│   ├── main.py
│   ├── market_intel.py
│   ├── models.py
│   ├── quant.py
│   └── static/
│       ├── app.js
│       ├── index.html
│       └── styles.css
├── tests/
│   ├── test_adapters.py
│   ├── test_arb.py
│   ├── test_engine.py
│   ├── test_live_games.py
│   └── test_market_intel.py
├── requirements.txt
└── README.md
```

## Run locally

```bash
cd "/Users/michaelduggan/Desktop/VSCode/KalshiScalpxr"
python3 -m pip install -r requirements.txt
python3 -m uvicorn app.main:app --reload --port 8042
```

Then open:

```text
http://127.0.0.1:8042
```

## Test

```bash
cd "/Users/michaelduggan/Desktop/VSCode/KalshiScalpxr"
python3 -m unittest discover -s tests
```

## Next extensions

1. Add signed private REST execution endpoints for live order entry once you want to move beyond paper
2. Introduce persisted order / fill storage in SQLite or Postgres
3. Add replay mode from stored market snapshots
4. Expand venue mapping coverage for equivalent contracts across exchanges
5. Upgrade `CrossVenueArbPlanner` to score real fees, fill risk, and hedge slippage
6. Add a broker router that can decide:
   - single-venue execution
   - hedge-on-fill
   - passive arb only
7. Add authenticated Polymarket execution only after legal, API, and risk controls are explicit

## Important note

This project is a paper-trading workstation scaffold. It is not a claim of profitable or compliant live execution.

## Public data source

- Open events: `GET /trade-api/v2/events?status=open&with_nested_markets=true`
- Open markets: `GET /trade-api/v2/markets?status=open&limit=1000&mve_filter=exclude`
- Polymarket Gamma markets: `GET /markets?active=true&closed=false`
- Public market-data guide: https://docs.kalshi.com/getting_started/quick_start_market_data

## Polymarket configuration

Polymarket scanning is enabled by default and uses public Gamma market data:

```bash
export POLYMARKET_ENABLE="true"
export POLYMARKET_GAMMA_BASE_URL="https://gamma-api.polymarket.com"
export POLYMARKET_REFRESH_SECONDS="45"
export POLYMARKET_MARKET_LIMIT="80"
```

Disable it when you want a Kalshi-only workstation:

```bash
export POLYMARKET_ENABLE="false"
```

This controls discovery only. Polymarket order placement is not implemented.

## Optional real-time WebSocket configuration

If you want near-real-time Kalshi ticker updates on top of the public market list, set:

```bash
export KALSHI_API_KEY_ID="your-api-key-id"
export KALSHI_PRIVATE_KEY_PATH="/absolute/path/to/your/kalshi-private.key"
export KALSHI_ENABLE_WS="true"
```

Optional knobs:

```bash
export KALSHI_USE_DEMO="false"
export KALSHI_REFRESH_SECONDS="30"
export KALSHI_OPEN_MARKET_LIMIT="180"
export KALSHI_EVENT_PAGE_LIMIT="8"
export KALSHI_OPEN_MARKET_PAGE_LIMIT="6"
export KALSHI_ENABLE_BROAD_MARKET_SYNC="true"
export KALSHI_MVE_FILTER="exclude"
export KALSHI_PRIORITY_SERIES="KXNBAGAME,KXNHLGAME,KXMLBGAME,KXUCLGAME,KXBTC,KXETH,KXHIGHNY,KXFEDDECISION,KXCPI"
export KALSHI_ENABLE_XGBOOST="true"
export KALSHI_XGBOOST_AUTO_RELOAD="true"
export KALSHI_XGBOOST_MODEL_PATH="/absolute/path/to/your/xgboost-model.json"
export LIVE_GAME_ENABLE="true"
export LIVE_GAME_SYNTHETIC="true"
export POLYMARKET_ENABLE="true"
export POLYMARKET_GAMMA_BASE_URL="https://gamma-api.polymarket.com"
export POLYMARKET_REFRESH_SECONDS="45"
export POLYMARKET_MARKET_LIMIT="80"
export ODDS_CONSENSUS_ENABLE="false"
```

Without those credentials, the workstation still works using public REST polling plus the manual `Refresh Markets` button.

If you prefer a file-based setup, create a local env file and source it before starting the app:

```bash
cd "/Users/michaelduggan/Desktop/VSCode/KalshiScalpxr"
cp .env.example .env
set -a
source .env
set +a
python3 -m uvicorn app.main:app --reload --port 8042
```

### Recommended local values

Use production market discovery unless you are explicitly testing on demo:

```bash
KALSHI_ENABLE_WS=true
KALSHI_USE_DEMO=false
KALSHI_REFRESH_SECONDS=30
KALSHI_OPEN_MARKET_LIMIT=180
KALSHI_EVENT_PAGE_LIMIT=8
KALSHI_OPEN_MARKET_PAGE_LIMIT=6
KALSHI_ENABLE_BROAD_MARKET_SYNC=true
KALSHI_MVE_FILTER=exclude
KALSHI_PRIORITY_SERIES=KXNBAGAME,KXNHLGAME,KXMLBGAME,KXUCLGAME,KXBTC,KXETH,KXHIGHNY,KXFEDDECISION,KXCPI
KALSHI_ENABLE_XGBOOST=true
KALSHI_XGBOOST_AUTO_RELOAD=true
KALSHI_XGBOOST_MODEL_PATH=
LIVE_GAME_ENABLE=true
LIVE_GAME_SYNTHETIC=true
POLYMARKET_ENABLE=true
POLYMARKET_GAMMA_BASE_URL=https://gamma-api.polymarket.com
POLYMARKET_REFRESH_SECONDS=45
POLYMARKET_MARKET_LIMIT=80
ODDS_CONSENSUS_ENABLE=false
```

### Where the credentials come from

According to Kalshi's official docs:

- create an API key from **Account & security -> API Keys**
- save the **API Key ID**
- download the **private key** file and keep the absolute path handy

Official references:

- Authenticated requests: https://docs.kalshi.com/getting_started/quick_start_authenticated_requests
- WebSockets: https://docs.kalshi.com/getting_started/quick_start_websockets
- Public market data: https://docs.kalshi.com/getting_started/quick_start_market_data
