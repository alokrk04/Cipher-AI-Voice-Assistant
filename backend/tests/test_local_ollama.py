import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from services import local_ollama


@pytest.mark.parametrize("shared", [True, False])
def test_only_starts_and_stops_owned_daemon(monkeypatch, tmp_path, shared):
    default = "http://localhost:11434"
    monkeypatch.setattr(local_ollama, "_local_install", lambda *_: ("ollama", tmp_path))
    monkeypatch.setattr(local_ollama, "_available", AsyncMock(side_effect=[shared, True]))
    # No system programs, sockets or actual model files needed.
    proc = AsyncMock()
    proc.returncode = None
    from unittest.mock import MagicMock
    proc.terminate = MagicMock()
    create = AsyncMock(return_value=proc)
    monkeypatch.setattr(local_ollama.asyncio, "create_subprocess_exec", create)
    async def run():
        sock = MagicMock()
        sock.return_value.__enter__.return_value.getsockname.return_value = ("127.0.0.1", 12000)
        monkeypatch.setattr(local_ollama, "socket", SimpleNamespace(socket=sock))
        async with local_ollama.voice_endpoint(default, "llama3.2") as url:
            assert url == (default if shared else "http://127.0.0.1:12000")
            proc.terminate.assert_not_called()

    asyncio.run(run())
    if shared:
        create.assert_not_called()
        proc.terminate.assert_not_called()
    else:
        assert create.call_args.kwargs["env"]["OLLAMA_NO_CLOUD"] == "true"
        proc.terminate.assert_called_once()
        proc.wait.assert_awaited_once()


def test_custom_endpoints_never_start_a_second_daemon(monkeypatch):
    monkeypatch.setenv("CIPHER_VOICE", "1")
    monkeypatch.setattr(local_ollama, "sys", SimpleNamespace(platform="darwin"))
    assert local_ollama._local_install("http://127.0.0.1:9999", "llama3.2") is None
    assert local_ollama._local_install("http://localhost:11434", "../other") is None
