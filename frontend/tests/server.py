"""Same-origin browser fixture with an isolated DB and no real actions or inference."""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import uvicorn
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

with tempfile.TemporaryDirectory() as temp:
    os.environ.update(
        DATABASE_PATH=str(Path(temp) / "test.db"), CLOUD_ENABLED="false", CIPHER_VOICE="0",
        CORS_ORIGINS="http://127.0.0.1:18765", ALLOWED_SHORTCUTS="",
        TERMINAL_ALLOWED_COMMANDS="date,uptime", CONFIRMATION_TTL_SECONDS="60",
    )
    from main import app
    from services import task_planning, system_actions, voice_commands, voice_tasks

    task_planning.browse = AsyncMock(return_value="Mock browser.")
    task_planning.handle_action_intent = AsyncMock(return_value="Mock desktop action.")
    task_planning._local_or_fallback = AsyncMock(return_value="Mock chat.")
    task_planning.sys = SimpleNamespace(platform="darwin")
    voice_commands.sys = SimpleNamespace(platform="darwin")
    voice_tasks.sys = SimpleNamespace(platform="test")
    system_actions.execute_terminal = AsyncMock(return_value={"success": True, "stdout": "Mock command finished."})
    voice_commands.open_windows_app = task_planning.open_windows_app = AsyncMock(return_value="Mock app.")
    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True))
    uvicorn.run(app, host="127.0.0.1", port=18765, log_level="warning")
