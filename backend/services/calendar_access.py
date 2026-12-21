from datetime import datetime

from .applescript_bridge import run_applescript
from .applescript_utils import applescript_quote, local_date

_RECORD_SEPARATOR = "\x1e"
_FIELD_SEPARATOR = "\x1f"


def _parse_events(raw: str) -> list[dict]:
    events = []
    for record in raw.split(_RECORD_SEPARATOR):
        parts = record.split(_FIELD_SEPARATOR)
        if len(parts) < 4:
            continue
        events.append({
            "title": parts[0],
            "start": parts[1],
            "end": parts[2],
            "calendar": parts[3],
        })
    return events


def fetch_today_events() -> list[dict]:
    script = """
    tell application "Calendar"
        set dayStart to (current date)
        set time of dayStart to 0
        set dayEnd to dayStart + (24 * 60 * 60) - 1
        set output to ""
        set recSep to ASCII character 30
        set fieldSep to ASCII character 31
        repeat with cal in every calendar
            set evs to every event of cal whose start date is greater than or equal to dayStart and start date is less than or equal to dayEnd
            repeat with ev in evs
                set output to output & (summary of ev) & fieldSep & (start date of ev) & fieldSep & (end date of ev) & fieldSep & (name of cal) & recSep
            end repeat
        end repeat
        return output
    end tell
    """
    return _parse_events(run_applescript(script))


def create_event(title: str, start: datetime, duration_minutes: int = 60) -> str:
    # Avoid locale-dependent AppleScript parsing of spoken dates.
    script = f"""
    {local_date(start)}
    set endDate to startDate + ({int(duration_minutes)} * minutes)
    tell application "Calendar"
        set targetCalendar to first calendar whose writable is true
        tell targetCalendar
            make new event with properties {{summary:{applescript_quote(title)}, start date:startDate, end date:endDate}}
        end tell
    end tell
    """
    return run_applescript(script)
