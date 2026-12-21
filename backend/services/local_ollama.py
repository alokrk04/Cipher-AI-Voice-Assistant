"""Optional launcher-owned Ollama for Macs whose default daemon uses another model store."""
import asyncio
import logging
import os
import re
import shutil
import socket
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

logger = logging.getLogger("uvicorn.error")


def _local_install(url: str, model: str) -> tuple[str, Path] | None:
    if sys.platform != "darwin" or os.getenv("CIPHER_VOICE") != "1":
        return None
    if url not in {"http://localhost:11434", "http://127.0.0.1:11434"}:
        return None
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]*(?::[A-Za-z0-9][\w.-]*)?", model):
        return None
    name, _, tag = model.partition(":")
    root = Path.home() / ".ollama" / "models"
    manifest = root / "manifests" / "registry.ollama.ai" / "library" / name / (tag or "latest")
    binary = shutil.which("ollama")
    if not binary or not manifest.is_file():
        return None
    return binary, root


async def _available(client: httpx.AsyncClient, url: str, model: str) -> bool:
    try:
        response = await client.post(url + "/api/show", json={"model": model})
        return response.is_success
    except httpx.HTTPError:
        return False


@asynccontextmanager
async def voice_endpoint(url: str, model: str):
    """Respect custom endpoints. Never download a model, prune files or stop a shared daemon."""
    install = _local_install(url, model)
    if not install:
        yield url
        return

    process = None
    selected = url
    try:
        async with httpx.AsyncClient(timeout=1.5, trust_env=False) as client:
            if not await _available(client, url, model):
                binary, root = install
                try:
                    with socket.socket() as sock:
                        sock.bind(("127.0.0.1", 0))
                        host = f"127.0.0.1:{sock.getsockname()[1]}"
                    env = {key: os.environ[key] for key in ("PATH", "HOME", "USER", "TMPDIR") if key in os.environ}
                    env.update(OLLAMA_HOST=host, OLLAMA_MODELS=str(root), OLLAMA_NOPRUNE="true", OLLAMA_NO_CLOUD="true")
                    process = await asyncio.create_subprocess_exec(
                        binary, "serve", env=env, stdin=asyncio.subprocess.DEVNULL,
                        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                    )
                    candidate = "http://" + host
                    async with asyncio.timeout(10):
                        while process.returncode is None:
                            await asyncio.sleep(0.25)
                            if await _available(client, candidate, model) and process.returncode is None:
                                logger.info("Using launcher-owned local Ollama")
                                selected = candidate
                                break
                except (OSError, TimeoutError):
                    logger.warning("Could not start local Ollama. Voice tools remain available.")
        yield selected
    finally:
        if process and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
