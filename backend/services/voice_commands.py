"""Only reviewed arguments and explicitly configured Shortcuts reach a process."""
import asyncio
import re
import sys
from urllib.parse import urlencode

from config import ALLOWED_SHORTCUTS, TERMINAL_ALLOWED_COMMANDS
from services import system_actions
from services.action_policy import PendingAction, UnsafeCommandError, validate_terminal_command

_ALIASES = {
    "who am i": "whoami",
    "who am i command": "whoami",
    "up time": "uptime",
    "disk space": "df -h /",
    "disk usage": "df -h /",
    "battery status": "pmset -g batt",
    "mac version": "sw_vers",
    "system version": "sw_vers",
    "today's date": "date",
}


def prepare_command(text: str) -> PendingAction | str:
    target = re.sub(r"^(?:run|execute)\s+", "", text, flags=re.I).strip()
    shortcut = re.fullmatch(r"(?:(?:the|my|a) )?(?:apple )?shortcut(?: (.*))?", target, re.I)
    if shortcut:
        if sys.platform != "darwin":
            return "Shortcuts requires macOS."
        spoken = (shortcut[1] or "").strip().casefold()
        name = next((item for item in ALLOWED_SHORTCUTS if item.casefold() == spoken), None)
        if not name:
            return "That shortcut isn't enabled. Add its exact name to ALLOWED_SHORTCUTS in your settings."

        async def run_shortcut():
            await system_actions._run_binary("/usr/bin/shortcuts", "run", name, timeout=45)
            return f"Finished the shortcut {name}."

        return PendingAction("run_terminal", "shortcut", f"Run the Apple shortcut {name}?", run_shortcut)

    raw = re.sub(r"^(?:(?:a |the )?(?:terminal |shell )?command|terminal|shell|script)\s+", "", target, flags=re.I)
    name = raw.casefold()
    command = _ALIASES.get(name, name if name in {"whoami", "date", "uptime", "df", "sw_vers"} else raw)
    try:
        validate_terminal_command(command)
    except UnsafeCommandError as exc:
        return str(exc)
    if sys.platform == "win32" and command not in {"whoami", "date", "uptime"}:
        return "On Windows the supported commands are who am I, date and uptime."
    if sys.platform not in {"darwin", "win32"}:
        return "Desktop commands are available on macOS and Windows."

    async def run():
        result = await system_actions.execute_terminal(command)
        if not result["success"]:
            return "The command failed or timed out."
        return result["stdout"][:300] or f"Finished {command}."

    return PendingAction("run_terminal", "run_terminal", f"Run terminal command {command}?", run)


async def open_windows_app(text: str) -> str:
    import os
    from pathlib import Path

    root = Path(os.environ["SystemRoot"])
    apps = {
        "calculator": root / "System32" / "calc.exe",
        "notepad": root / "System32" / "notepad.exe",
        "paint": root / "System32" / "mspaint.exe",
        "file explorer": root / "explorer.exe",
    }
    name = re.sub(r"^(?:open|start|launch)\s+", "", text.lower())
    if name not in apps:
        return "On Windows I can open Calculator, Notepad, Paint or File Explorer."
    await asyncio.to_thread(os.startfile, str(apps[name]))
    return f"Opening {name}."


def command_help() -> str:
    commands = {"date": "date", "whoami": "who am I", "uptime": "uptime"}
    if sys.platform == "darwin":
        commands.update({"sw_vers": "system version", "pmset": "battery status", "df": "disk space"})
    names = [name for cmd, name in commands.items() if cmd in TERMINAL_ALLOWED_COMMANDS]
    answer = "Say run command followed by " + ", ".join(names) + "." if names else "Terminal commands are disabled."
    if sys.platform == "darwin" and ALLOWED_SHORTCUTS:
        answer += " Say run shortcut followed by " + ", ".join(ALLOWED_SHORTCUTS) + "."
    return answer


_SITES = {
    "google": "https://www.google.com/",
    "google maps": "https://maps.google.com/",
    "github": "https://github.com/",
    "git hub": "https://github.com/",
    "gmail": "https://mail.google.com/",
    "youtube": "https://www.youtube.com/",
}
_SEARCH = re.compile(r"^(?:search (?:the web|google|youtube) for|google) (.+)$", re.I)


def is_web_command(text: str) -> bool:
    return bool(_SEARCH.fullmatch(text) or (text.lower().startswith("open ") and text[5:].lower() in _SITES))


async def browse(text: str) -> str:
    # Only a fixed HTTPS destination can be opened. The request is a query value.
    match = _SEARCH.fullmatch(text)
    if match:
        if text.lower().startswith("search youtube for "):
            url = _SITES["youtube"] + "results?" + urlencode({"search_query": match[1]})
        else:
            url = _SITES["google"] + "search?" + urlencode({"q": match[1]})
        response = f"Opening search results for {match[1]}."
    else:
        url = _SITES[text[5:].lower()]
        response = f"Opening {text[5:]}."
    if sys.platform == "darwin":
        await system_actions._run_binary("/usr/bin/open", url)
    elif sys.platform == "win32":
        import os

        await asyncio.to_thread(os.startfile, url)
    else:
        return "Opening websites requires macOS or Windows."
    return response
