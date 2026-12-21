import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from typing import Any, Awaitable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import CORS_ORIGINS, HOST, PORT, OLLAMA_MODEL, OLLAMA_URL
from routers.websocket import router as ws_router
from services.memory_management import init_db, recent_entries
from services.system_actions import get_active_app, get_system_info
from services.system_info import battery_status, wifi_status
from services.local_ollama import voice_endpoint
from services.task_planning import close_http_client, get_http_client
from services.task_store import init_tasks

logger = logging.getLogger(__name__)


async def _safe(awaitable: Awaitable[Any], fallback: Any) -> Any:
    try:
        return await awaitable
    except Exception:
        logger.exception("Status probe failed")
        return fallback


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    init_tasks()
    async with voice_endpoint(OLLAMA_URL, OLLAMA_MODEL) as endpoint:
        get_http_client(endpoint)
        try:
            yield
        finally:
            await close_http_client()


app = FastAPI(title="CIPHER AI Assistant — Siri for macOS", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

app.include_router(ws_router)


@app.get("/")
async def root():
    return {
        "name": "CIPHER",
        "version": "1.1.0",
        "status": "online",
        "description": "macOS AI Assistant — like Siri for your Mac",
    }


@app.get("/status")
async def full_status():
    if sys.platform != "darwin":
        return {"desktop_actions": False}
    loop = asyncio.get_running_loop()
    batt, wifi, sys_info, active_app = await asyncio.gather(
        _safe(loop.run_in_executor(None, battery_status), {}),
        _safe(loop.run_in_executor(None, wifi_status), {}),
        _safe(get_system_info(), {}),
        _safe(get_active_app(), "Unknown"),
    )
    return {
        "system": sys_info,
        "battery": batt,
        "wifi": wifi,
        "active_app": active_app,
    }


@app.get("/history")
async def get_history(limit: int = 20):
    limit = max(1, min(limit, 100))
    return await asyncio.to_thread(recent_entries, limit)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=HOST, port=PORT, reload=False)
