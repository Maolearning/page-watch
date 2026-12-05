import asyncio
import json
import os
from collections import deque
from datetime import datetime
from typing import Deque, Dict, List, Set

from fastapi import FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
import uvicorn

BASE_DIR = "/opt/page-watch"
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
HISTORY_PATH = os.path.join(BASE_DIR, "push_history.json")

app = FastAPI(title="Page Watch Push Gateway", version="1.0.0")


class NoticeItem(BaseModel):
    id: str
    title: str
    url: str


class WebhookPayload(BaseModel):
    time: str
    count: int
    items: List[NoticeItem]


def load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def load_history() -> List[dict]:
    if not os.path.exists(HISTORY_PATH):
        return []
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_history(records: List[dict]) -> None:
    tmp = f"{HISTORY_PATH}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(records[-100:], f, ensure_ascii=False, indent=2)
    os.replace(tmp, HISTORY_PATH)


history_queue: Deque[dict] = deque(load_history(), maxlen=100)
active_sockets: Set[WebSocket] = set()
socket_lock = asyncio.Lock()


async def broadcast_event(event: dict) -> None:
    async with socket_lock:
        targets = list(active_sockets)

    dead: List[WebSocket] = []
    message = json.dumps(event, ensure_ascii=False)
    for ws in targets:
        try:
            await ws.send_text(message)
        except Exception:
            dead.append(ws)

    if dead:
        async with socket_lock:
            for ws in dead:
                active_sockets.discard(ws)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "connected_clients": len(active_sockets),
        "history_count": len(history_queue),
    }


@app.get("/api/history")
async def get_history(token: str = Query(default="")) -> dict:
    cfg = load_config()
    expected_ws_token = str(cfg.get("ws_token", "")).strip()
    if expected_ws_token and token != expected_ws_token:
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"items": list(history_queue)}


@app.post("/webhook")
async def receive_webhook(
    payload: WebhookPayload,
    x_watch_token: str = Header(default=""),
) -> dict:
    cfg = load_config()
    expected_webhook_token = str(cfg.get("webhook_token", "")).strip()
    if expected_webhook_token and x_watch_token != expected_webhook_token:
        raise HTTPException(status_code=401, detail="Invalid webhook token")

    event = {
        "type": "notice_update",
        "received_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "time": payload.time,
        "count": payload.count,
        "items": [item.model_dump() for item in payload.items],
    }

    history_queue.append(event)
    save_history(list(history_queue))
    await broadcast_event(event)

    return {"ok": True, "pushed_clients": len(active_sockets)}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(default="")) -> None:
    cfg = load_config()
    expected_ws_token = str(cfg.get("ws_token", "")).strip()
    if expected_ws_token and token != expected_ws_token:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    async with socket_lock:
        active_sockets.add(websocket)

    # 连接建立后主动发送最近 10 条历史记录，便于客户端对齐状态
    recent = list(history_queue)[-10:]
    if recent:
        try:
            await websocket.send_text(
                json.dumps({"type": "history_sync", "items": recent}, ensure_ascii=False)
            )
        except Exception:
            pass

    try:
        while True:
            raw = await websocket.receive_text()
            if raw.strip().lower() == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        async with socket_lock:
            active_sockets.discard(websocket)


if __name__ == "__main__":
    cfg = load_config()
    host = str(cfg.get("ws_host", "0.0.0.0")).strip() or "0.0.0.0"
    port = int(cfg.get("ws_port", 8765))
    uvicorn.run(app, host=host, port=port, log_level="info")
