import asyncio
import time
import json
import logging
import re

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from config import CONFIRMATION_TTL_SECONDS, CORS_ORIGINS, MAX_MESSAGE_LENGTH
from services import task_store
from models import WSMessage
from services.action_policy import PendingAction
from services.task_planning import execute_pending_action, process_intent

logger = logging.getLogger("uvicorn.error")

router = APIRouter()


def chunk_response(text: str, max_length: int = 120) -> list[str]:
    text = text.strip()
    if not text:
        return []

    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    buffer = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        while len(sentence) > max_length:
            split_at = sentence.rfind(" ", 0, max_length)
            if split_at <= 0:
                split_at = max_length
            if buffer:
                chunks.append(buffer)
                buffer = ""
            chunks.append(sentence[:split_at].strip())
            sentence = sentence[split_at:].strip()
        if not sentence:
            continue
        candidate = f"{buffer} {sentence}".strip() if buffer else sentence
        if len(candidate) > max_length and buffer:
            chunks.append(buffer)
            buffer = sentence
        else:
            buffer = candidate

    if buffer:
        chunks.append(buffer)
    return [chunk for chunk in chunks if chunk]


async def _send_response(websocket: WebSocket, response: str, streamed: bool = False) -> None:
    for chunk in ([] if streamed else chunk_response(response)):
        await websocket.send_json({
            "type": "fragment",
            "text": chunk,
            "state": "speaking",
        })
    await websocket.send_json({
        "type": "response",
        "text": response,
        "state": "speaking",
    })
    await websocket.send_json({"type": "state", "state": "idle"})


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    origin = websocket.headers.get("origin")
    if origin not in CORS_ORIGINS:
        await websocket.close(code=1008, reason="Origin not allowed")
        return

    await websocket.accept()
    pending: PendingAction | None = None

    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > MAX_MESSAGE_LENGTH * 4:
                await websocket.send_json({"type": "error", "text": "Message is too large."})
                continue

            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError("Message must be a JSON object")
                message = WSMessage.model_validate(data)
            except (json.JSONDecodeError, ValueError, ValidationError):
                await websocket.send_json({"type": "error", "text": "Invalid message format."})
                continue

            # Agenda updates do not start a new turn or invalidate a pending decision.
            if message.type in ("task_sync", "task_ack"):
                try:
                    if message.type == "task_sync":
                        rows = await asyncio.to_thread(task_store.upcoming)
                        await websocket.send_json({"type": "tasks", "items": rows, "now": time.time()})
                    elif message.task_id and message.due:
                        await asyncio.to_thread(task_store.acknowledge, message.task_id, message.due, time.time())
                except Exception:
                    logger.exception("Task sync failed")
                    await websocket.send_json({"type": "tasks_error"})
                continue

            if message.type == "cancel":
                if pending is not None and message.id == pending.id:
                    pending = None
                await websocket.send_json({"type": "cancelled", "text": "Action cancelled."})
                await websocket.send_json({"type": "state", "state": "idle"})
                continue

            if message.type in ("confirm", "voice_confirm"):
                if pending is None or message.id != pending.id:
                    await websocket.send_json({"type": "error", "text": "No matching action to confirm."})
                    continue
                if pending.is_expired():
                    pending = None
                    await websocket.send_json({"type": "error", "text": "That confirmation expired."})
                    await websocket.send_json({"type": "state", "state": "idle"})
                    continue
                if message.type == "voice_confirm" and message.code != pending.voice_code:
                    pending = None
                    await websocket.send_json({"type": "error", "text": "Code mismatch. Action cancelled."})
                    continue
                action = pending
                pending = None
                await websocket.send_json({"type": "state", "state": "thinking"})
                response = await execute_pending_action(action)
                await _send_response(websocket, response)
                continue

            text = (message.text or "").strip()
            if not text:
                continue
            if len(text) > MAX_MESSAGE_LENGTH:
                await websocket.send_json({"type": "error", "text": "Message is too long."})
                continue

            pending = None
            await websocket.send_json({"type": "state", "state": "thinking"})

            started = time.monotonic()
            streamed = False

            async def emit(phrase: str) -> None:
                nonlocal streamed
                await websocket.send_json({"type": "fragment", "text": phrase, "state": "speaking"})
                if not streamed:
                    logger.info("event=first_fragment elapsed_ms=%.1f", (time.monotonic()-started)*1000)
                streamed = True

            try:
                result = await process_intent(text, emit)
            except Exception:
                logger.exception("Unhandled intent processing error")
                await websocket.send_json({"type": "error", "text": "Internal error. Please try again."})
                await websocket.send_json({"type": "state", "state": "idle"})
                continue

            if isinstance(result, PendingAction):
                pending = result
                await websocket.send_json({
                    "type": "confirmation",
                    "id": result.id,
                    "action": result.action,
                    "code": result.voice_code,
                    "expires_in": CONFIRMATION_TTL_SECONDS,
                    "text": result.description,
                })
                await websocket.send_json({"type": "state", "state": "idle"})
                continue

            await _send_response(websocket, result, streamed)

    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket connection failed")
        try:
            await websocket.send_json({"type": "error", "text": "Connection error."})
        except Exception:
            pass
