"""Incremental Ollama output for the browser speech queue."""
import json
import re
from collections.abc import AsyncIterable, Awaitable, Callable

Emit = Callable[[str], Awaitable[None]]


class InterruptedStream(Exception):
    """Do not replay or switch providers after delivering output."""


async def consume(lines: AsyncIterable[str], emit: Emit | None) -> str:
    full = pending = ""
    started = False
    try:
        async for line in lines:
            if not line.strip():
                continue
            frame = json.loads(line)
            if frame.get("error"):
                raise ValueError("Provider error")
            delta = frame.get("response", "")
            if not isinstance(delta, str) or len(full) + len(delta) > 8192:
                raise ValueError("Invalid model output")
            full += delta
            pending += delta
            while emit and pending:
                boundary = re.search(r"[.!?](?=\s)|\n", pending[:121])
                if boundary:
                    end = boundary.end()
                elif len(pending) >= 120:
                    end = pending.rfind(" ", 1, 120)
                    if end < 0:
                        end = 120
                else:
                    break
                phrase, pending = pending[:end].strip(), pending[end:].lstrip()
                if phrase:
                    started = True
                    await emit(phrase)
            if frame.get("done") is True:
                if not full.strip():
                    raise ValueError("Empty reply")
                if emit and pending.strip():
                    started = True
                    await emit(pending.strip())
                return full.strip()
        raise ValueError("Incomplete reply")
    except Exception as exc:
        if started:
            raise InterruptedStream from exc
        raise
