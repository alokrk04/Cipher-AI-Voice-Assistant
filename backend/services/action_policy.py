import os
import secrets
import shlex
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from config import CONFIRMATION_TTL_SECONDS, TERMINAL_ALLOWED_COMMANDS

_SHELL_META = set(";|&><`\n\r")


class UnsafeCommandError(ValueError):
    pass


@dataclass
class PendingAction:
    intent: str
    action: str
    description: str
    execute: Callable[[], Awaitable[str]]
    id: str = field(default_factory=lambda: secrets.token_urlsafe(8))
    voice_code: str = field(default_factory=lambda: str(10 + secrets.randbelow(90)))
    created_at: float = field(default_factory=time.monotonic)

    def is_expired(self) -> bool:
        return time.monotonic() - self.created_at > CONFIRMATION_TTL_SECONDS


def validate_terminal_command(command: str) -> list[str]:
    if not command.strip():
        raise UnsafeCommandError("The command is empty.")
    if any(char in command for char in _SHELL_META):
        raise UnsafeCommandError("Shell operators are not allowed.")
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise UnsafeCommandError("The command could not be parsed.") from exc
    if not argv:
        raise UnsafeCommandError("The command is empty.")
    executable = os.path.basename(argv[0]).lower()
    if "/" in argv[0] or executable not in TERMINAL_ALLOWED_COMMANDS:
        allowed = ", ".join(sorted(TERMINAL_ALLOWED_COMMANDS)) or "none"
        raise UnsafeCommandError(f"Commands are limited to: {allowed}.")
    forms = {
        "date": [[], ["+%Y-%m-%d"]],
        "uptime": [[]], "df": [[], ["-h"], ["-h", "/"]],
        "whoami": [[]], "sw_vers": [[]], "pmset": [["-g", "batt"]],
    }
    if argv[0] != executable or argv[1:] not in forms.get(executable, []):
        raise UnsafeCommandError("Unsupported command arguments.")
    return argv
