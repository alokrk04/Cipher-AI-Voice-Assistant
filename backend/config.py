import os
from pathlib import Path

from dotenv import load_dotenv

env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path, override=False)

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
CLOUD_ENABLED = os.getenv("CLOUD_ENABLED", "false").lower() == "true"
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
DATABASE_PATH = os.environ.get("DATABASE_PATH", "cipher_memory.db")

if not os.path.isabs(DATABASE_PATH):
    DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), DATABASE_PATH)

HOST = os.environ.get("HOST", "127.0.0.1")
if HOST not in {"127.0.0.1", "::1", "localhost"}:
    raise RuntimeError("HOST must be a loopback address (127.0.0.1, ::1, or localhost)")

PORT = int(os.environ.get("PORT", "8765"))
if not 1 <= PORT <= 65535:
    raise RuntimeError("PORT must be between 1 and 65535")

_default_origins = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:8765,http://127.0.0.1:8765"
)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", _default_origins).split(",")
    if origin.strip()
]
if not CORS_ORIGINS or "*" in CORS_ORIGINS:
    raise RuntimeError("CORS_ORIGINS must list explicit local origins; wildcards are not allowed")

# Commands the voice assistant may request after an explicit user confirmation.
# Set TERMINAL_ALLOWED_COMMANDS to an empty string to disable the terminal action.
_default_allowed_commands = "date,uptime,df,whoami,sw_vers,pmset"
TERMINAL_ALLOWED_COMMANDS = {
    command.strip().lower()
    for command in os.environ.get("TERMINAL_ALLOWED_COMMANDS", _default_allowed_commands).split(",")
    if command.strip()
}

MAX_MESSAGE_LENGTH = max(1, int(os.environ.get("MAX_MESSAGE_LENGTH", "2000")))
CONFIRMATION_TTL_SECONDS = max(1, int(os.environ.get("CONFIRMATION_TTL_SECONDS", "60")))

# Voice input can select an enabled name. It cannot supply Shortcut arguments.
ALLOWED_SHORTCUTS = tuple(
    item.strip() for item in os.getenv("ALLOWED_SHORTCUTS", "").split(",")
    if item.strip() and not item.strip().startswith("-")
)
