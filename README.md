# KalshiScalpxr

KalshiScalpxr is a Kalshi-first prediction-market workstation built for paper scalping now and cross-exchange research later.

It is designed to feel like an operator desk rather than a script:

- current open Kalshi markets in a normalized YES/NO format
- configurable paper strategy loop and manual ticket
- live watchlist, focus panel, order state, fills, and logs
- clean adapter boundaries so a second venue can plug in later without rewriting the UI

The goal is to let you iterate on market selection, execution logic, and risk controls in one place before you decide how far to push live routing.

## Feature Highlights

- **Present market discovery:** pulls current open Kalshi markets from the public REST API, including broad open-market pagination plus configured priority series
- **Near-term priority:** ranks markets resolving in the next 0-48 hours above long-dated contracts, while still accounting for spread, liquidity, and volume
- **Paper execution lane:** strategy and manual orders stay simulated even when market data is live
- **Active bet tracking:** live paper positions, working orders, target progress, and take-profit timing
- **Quant timing layer:** probability/EV suggestions with an optional XGBoost model hook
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
   - current open contracts loaded from Kalshi's public REST endpoints
   - best default mode if you want present market options without credentials
3. **Live WebSocket assisted**
   - same live market list, but with authenticated ticker updates layered on top
   - requires a Kalshi API key ID and private key

The MVP is intentionally opinionated:

- execution is **Kalshi-first**
- trading is **paper-only**
- live trading is represented as a **scaffold**, not an enabled feature
- cross-exchange arbitrage is treated as a **future module**, not an MVP dependency

That keeps the first version useful and safe while preserving the architecture needed for a second venue later.

## What it does

- Polls current open Kalshi markets through the public REST API and streams the normalized watchlist through a FastAPI backend and WebSocket channel
- Prioritizes the live watchlist by resolution window so 24-48 hour markets surface ahead of long-dated, high-volume contracts
- Merges broad open-market pages with configured priority series, defaulting to sports, crypto, weather, and macro tickers so important contracts are not buried behind Kalshi's general feed order
- Generates scalping timing suggestions from event probability, model probability, passive/cross EV, spread, and time-to-close
- Can load an XGBoost probability model from `KALSHI_XGBOOST_MODEL_PATH`, with a built-in heuristic fallback when no model is configured
- Optionally upgrades to authenticated Kalshi ticker WebSocket updates when API credentials are configured
- Normalizes YES / NO order logic so the system can support multi-venue comparison later
- Emits canonical market IDs and arb-readiness scores so a future Polymarket adapter can publish comparable books into the same normalized shape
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
2. Architect it so a **second venue adapter** can plug in later
3. Treat **cross-exchange arb** as a future module, not MVP scope

### Current modules

- `app/adapters.py`
  - `KalshiPaperAdapter`: active execution + market-data path for MVP
  - `SecondaryVenueScaffoldAdapter`: dormant second-venue boundary
- `app/arb.py`
  - `CrossVenueArbPlanner`: future comparison layer, currently non-executing
- `app/engine.py`
  - orchestration, paper order handling, strategy loop, positions, fills, risk logic
- `app/main.py`
  - FastAPI app, REST controls, and WebSocket snapshot stream
- `app/quant.py`
  - probability model interface, heuristic fallback, and optional XGBoost loading

## Why this shape matters

This keeps you from hard-coding a one-off Kalshi bot that becomes painful to extend later.

When you add a second venue, you should be able to:

- ingest the second venue into the same normalized market model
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
│   ├── main.py
│   ├── models.py
│   ├── quant.py
│   └── static/
│       ├── app.js
│       ├── index.html
│       └── styles.css
├── tests/
│   ├── test_adapters.py
│   └── test_engine.py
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
4. Add venue mapping for equivalent contracts across exchanges
5. Upgrade `CrossVenueArbPlanner` to score fees, fill risk, and hedge slippage
6. Add a broker router that can decide:
   - single-venue execution
   - hedge-on-fill
   - passive arb only

## Important note

This project is a paper-trading workstation scaffold. It is not a claim of profitable or compliant live execution.

## Public data source

- Open events: `GET /trade-api/v2/events?status=open&with_nested_markets=true`
- Open markets: `GET /trade-api/v2/markets?status=open&limit=1000&mve_filter=exclude`
- Public market-data guide: https://docs.kalshi.com/getting_started/quick_start_market_data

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
export KALSHI_XGBOOST_MODEL_PATH="/absolute/path/to/your/xgboost-model.json"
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
KALSHI_XGBOOST_MODEL_PATH=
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
