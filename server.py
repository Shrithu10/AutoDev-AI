"""
AutoDev AI — FastAPI WebSocket server.

Runs the LangGraph pipeline in a background thread and streams
agent events to the connected browser via WebSocket.

Start with:
    uvicorn server:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import queue
import threading

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from core.orchestrator import run_pipeline

app = FastAPI(title="AutoDev AI", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    try:
        # First message must be {"idea": "...", "api_key": "sk-ant-..."}
        data = await websocket.receive_json()
        idea    = (data.get("idea") or "").strip()
        api_key = (data.get("api_key") or "").strip()

        if not idea:
            await websocket.send_json({"type": "error", "message": "idea is required"})
            return
        if not api_key:
            await websocket.send_json({"type": "error", "message": "api_key is required"})
            return

        event_queue: queue.Queue = queue.Queue()
        loop = asyncio.get_event_loop()

        def run_in_thread():
            try:
                run_pipeline(idea, api_key, event_queue)
            except Exception as exc:
                event_queue.put({"type": "error", "message": str(exc)})
            finally:
                event_queue.put(None)   # sentinel — signals stream end

        thread = threading.Thread(target=run_in_thread, daemon=True)
        thread.start()

        # Forward events to the WebSocket until sentinel
        while True:
            event = await loop.run_in_executor(None, event_queue.get)
            if event is None:
                break
            try:
                await websocket.send_json(event)
            except WebSocketDisconnect:
                return

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass
