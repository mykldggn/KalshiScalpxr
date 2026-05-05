from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .engine import TradingEngine


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="KalshiScalpxr", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

engine = TradingEngine()
clients: set[WebSocket] = set()
engine_task: asyncio.Task | None = None


class ModePayload(BaseModel):
    mode: str = Field(pattern="^(paper|live_scaffold)$")


class StrategyPayload(BaseModel):
    enabled: bool
    focusTicker: str
    orderSize: int = Field(ge=1, le=10)
    edgeThresholdCents: float = Field(ge=0.5, le=20.0)
    profitTargetCents: float = Field(ge=0.5, le=20.0)
    cooldownSeconds: int = Field(ge=1, le=120)
    maxOpenOrders: int = Field(ge=1, le=20)


class RiskPayload(BaseModel):
    maxPositionPerMarket: int = Field(ge=1, le=100)
    maxGrossExposure: float = Field(ge=10.0, le=5000.0)
    maxDailyLoss: float = Field(ge=5.0, le=2000.0)
    killSwitch: bool


class OrderPayload(BaseModel):
    ticker: str
    side: str = Field(pattern="^(yes|no)$")
    action: str = Field(pattern="^(buy|sell)$")
    price: float = Field(gt=0.0, lt=1.0)
    quantity: int = Field(ge=1, le=50)
    postOnly: bool = False


def _payload_dict(payload: BaseModel) -> dict:
    if hasattr(payload, "model_dump"):
        return payload.model_dump()
    return payload.dict()


async def _engine_loop() -> None:
    while True:
        state = engine.tick()
        stale_clients: list[WebSocket] = []
        for client in list(clients):
            try:
                await client.send_json({"type": "snapshot", "payload": state})
            except Exception:
                stale_clients.append(client)
        for client in stale_clients:
            with suppress(KeyError):
                clients.remove(client)
        await asyncio.sleep(1)


@app.on_event("startup")
async def startup_event() -> None:
    global engine_task
    try:
        engine.refresh_markets()
    except Exception:
        pass
    if engine_task is None:
        engine_task = asyncio.create_task(_engine_loop())


@app.on_event("shutdown")
async def shutdown_event() -> None:
    global engine_task
    if engine_task is not None:
        engine_task.cancel()
        with suppress(asyncio.CancelledError):
            await engine_task
        engine_task = None
    engine.shutdown()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/state")
def state() -> dict:
    return engine.snapshot()


@app.post("/api/markets/refresh")
def refresh_markets() -> dict:
    return engine.refresh_markets()


@app.post("/api/mode")
def set_mode(payload: ModePayload) -> dict:
    return engine.set_mode(payload.mode)  # type: ignore[arg-type]


@app.post("/api/strategy")
def update_strategy(payload: StrategyPayload) -> dict:
    return engine.update_strategy(_payload_dict(payload))


@app.post("/api/risk")
def update_risk(payload: RiskPayload) -> dict:
    return engine.update_risk(_payload_dict(payload))


@app.post("/api/order")
def place_order(payload: OrderPayload) -> dict:
    try:
        return engine.place_order(_payload_dict(payload))
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/orders/{order_id}/cancel")
def cancel_order(order_id: str) -> dict:
    try:
        return engine.cancel_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/emergency-stop")
def emergency_stop() -> dict:
    return engine.emergency_stop()


@app.post("/api/reset")
def reset_paper() -> dict:
    return engine.reset_paper()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    clients.add(websocket)
    await websocket.send_json({"type": "snapshot", "payload": engine.snapshot()})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        with suppress(KeyError):
            clients.remove(websocket)
