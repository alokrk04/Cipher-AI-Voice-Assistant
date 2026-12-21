from datetime import datetime
import re
import shutil
import subprocess

from services.applescript_utils import applescript_quote, local_date

_RECORD_SEPARATOR = "\x1e"
_FIELD_SEPARATOR = "\x1f"


class CommandError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int = 10) -> str:
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CommandError(str(exc)) from exc
    if result.returncode != 0:
        raise CommandError(result.stderr.strip() or f"Command failed: {cmd[0]}")
    return result.stdout.strip()


def _osascript(script: str, timeout: int = 10) -> str:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CommandError(str(exc)) from exc
    if result.returncode != 0:
        raise CommandError(result.stderr.strip() or "AppleScript failed")
    return result.stdout.strip()


def _parse_battery(raw: str) -> dict:
    info = {"present": False, "charging": False, "percent": None, "remaining": "unknown"}
    for line in raw.split("\n"):
        if "InternalBattery" not in line and "AppleInternalBattery" not in line:
            continue
        info["present"] = True
        parts = line.split("\t")[-1] if "\t" in line else line
        percent_match = re.search(r"(\d+)%", parts)
        if percent_match:
            info["percent"] = int(percent_match.group(1))

        lower = parts.lower()
        info["charging"] = bool(
            re.search(r"\bcharging\b", lower) or "ac attached" in lower
        )
        remaining_match = re.search(r"(\d+:\d+)\s+remaining", parts, re.IGNORECASE)
        if remaining_match:
            info["remaining"] = remaining_match.group(1)
    return info


def battery_status() -> dict:
    try:
        raw = _run(["pmset", "-g", "batt"])
    except CommandError:
        return {"present": False, "charging": False, "percent": None, "remaining": "unknown"}
    return _parse_battery(raw)


def _wifi_device() -> str | None:
    try:
        raw = _run(["networksetup", "-listallhardwareports"])
    except CommandError:
        return None
    lines = raw.split("\n")
    for index, line in enumerate(lines):
        if line.strip() == "Hardware Port: Wi-Fi" and index + 1 < len(lines):
            device_line = lines[index + 1]
            if ":" in device_line:
                return device_line.split(":", 1)[1].strip()
    return None


def _parse_wifi_summary(raw: str) -> dict:
    info = {"ssid": None, "signal": None, "connected": False}
    for line in raw.split("\n"):
        stripped = line.strip()
        if stripped.startswith("SSID :"):
            value = stripped.split(":", 1)[1].strip()
            if value:
                info["ssid"] = value
                info["connected"] = True
        elif stripped.startswith("RSSI :"):
            try:
                info["signal"] = int(stripped.split(":", 1)[1].strip())
            except ValueError:
                pass
    return info


def wifi_status() -> dict:
    info = {"ssid": None, "signal": None, "connected": False}
    device = _wifi_device()
    if device:
        try:
            info.update(_parse_wifi_summary(_run(["ipconfig", "getsummary", device])))
        except CommandError:
            pass

    if not info["connected"]:
        try:
            profile = _run(["system_profiler", "SPAirPortDataType"])
            if "Status: Connected" in profile:
                info["connected"] = True
                ssid_match = re.search(
                    r"Current Network Information:\s*\n\s*(.+?):", profile
                )
                if ssid_match:
                    info["ssid"] = ssid_match.group(1).strip()
                signal_match = re.search(r"Signal / Noise:\s*(-?\d+)\s*dBm", profile)
                if signal_match:
                    info["signal"] = int(signal_match.group(1))
        except CommandError:
            pass
    return info


def system_load() -> dict:
    try:
        uptime_raw = _run(["uptime"])
    except CommandError:
        uptime_raw = ""
    try:
        load_raw = _run(["sysctl", "-n", "vm.loadavg"])
    except CommandError:
        load_raw = ""
    try:
        disk_raw = _run(["df", "-h", "/"])
    except CommandError:
        disk_raw = ""
    return {
        "uptime": uptime_raw,
        "load": load_raw,
        "disk": disk_raw,
    }


def get_frontmost_app() -> str:
    try:
        return _osascript('tell app "System Events" to get name of first process whose frontmost is true')
    except CommandError:
        return "Unknown"


def get_volume() -> int | None:
    try:
        return int(_osascript("output volume of (get volume settings)"))
    except (CommandError, ValueError):
        return None


def set_volume(level: int) -> str:
    level = max(0, min(100, level))
    _osascript(f"set volume output volume {level}")
    return f"Volume set to {level}%"


def get_brightness() -> float | None:
    cli = shutil.which("brightness")
    if not cli:
        return None
    try:
        raw = _run([cli, "-l"])
    except CommandError:
        return None
    for line in raw.split("\n"):
        if "brightness" in line.lower():
            try:
                return float(line.split()[-1])
            except (ValueError, IndexError):
                pass
    return None


def set_brightness(level: float) -> str:
    cli = shutil.which("brightness")
    if not cli:
        raise RuntimeError(
            "The optional 'brightness' command is not installed. Install it with: brew install brightness"
        )
    level = max(0.0, min(1.0, level))
    _run([cli, str(level)])
    return f"Brightness set to {int(level * 100)}%"


def lock_screen() -> str:
    try:
        _osascript('tell app "System Events" to keystroke "q" using {control down, command down}')
        return "Screen locked."
    except CommandError:
        return "Could not lock the screen. Use Control-Command-Q and check Accessibility permission."


def sleep() -> str:
    try:
        _run(["pmset", "sleepnow"])
        return "System going to sleep."
    except CommandError:
        return "Could not put the system to sleep."


def empty_trash() -> str:
    _osascript('tell app "Finder" to empty the trash')
    return "Trash emptied."


def get_clipboard() -> str:
    try:
        return _run(["pbpaste"])
    except CommandError:
        return ""


def set_clipboard(text: str) -> str:
    subprocess.run(["pbcopy"], input=text.encode(), timeout=5, check=False)
    return "Copied to clipboard."


def get_reminders() -> list[dict]:
    script = """
    tell app "Reminders"
        set output to ""
        set recSep to ASCII character 30
        set fieldSep to ASCII character 31
        try
            set allLists to every list
            repeat with lst in allLists
                set reminderItems to every reminder in lst
                repeat with r in reminderItems
                    if completed of r is false then
                        set output to output & (name of lst) & fieldSep & (name of r) & recSep
                    end if
                end repeat
            end repeat
        end try
        return output
    end tell
    """
    raw = _osascript(script)
    items = []
    for record in raw.split(_RECORD_SEPARATOR):
        if _FIELD_SEPARATOR not in record:
            continue
        list_name, title = record.split(_FIELD_SEPARATOR, 1)
        items.append({"list": list_name, "title": title})
    return items


def create_reminder(title: str, due: datetime | None = None) -> str:
    timing = ", due date:startDate, remind me date:startDate" if due else ""
    script = f"""
    {local_date(due) if due else ""}
    tell application "Reminders"
        make new reminder at end of reminders of default list with properties {{name:{applescript_quote(title)}{timing}}}
    end tell
    """
    return _osascript(script)


def get_contacts(query: str = "") -> list[dict]:
    script = """
    tell app "Contacts"
        set output to ""
        set recSep to ASCII character 30
        set fieldSep to ASCII character 31
        try
            set people to every person
            repeat with p in people
                set phoneText to ""
                repeat with ph in phones of p
                    set phoneText to phoneText & (value of ph) & ", "
                end repeat
                set emailText to ""
                repeat with em in emails of p
                    set emailText to emailText & (value of em) & ", "
                end repeat
                set output to output & (name of p) & fieldSep & phoneText & fieldSep & emailText & recSep
            end repeat
        end try
        return output
    end tell
    """
    raw = _osascript(script, timeout=15)
    contacts = []
    for record in raw.split(_RECORD_SEPARATOR):
        parts = record.split(_FIELD_SEPARATOR)
        if len(parts) < 3:
            continue
        name, phones, emails = parts[0], parts[1], parts[2]
        if not query or query.lower() in name.lower() or query.lower() in emails.lower():
            contacts.append({"name": name, "phone": phones, "email": emails})
    return contacts
