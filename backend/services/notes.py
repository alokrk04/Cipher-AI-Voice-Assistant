from .applescript_bridge import run_applescript
from .applescript_utils import applescript_quote

_RECORD_SEPARATOR = "\x1e"
_FIELD_SEPARATOR = "\x1f"


def _parse_notes(raw: str) -> list[dict]:
    notes = []
    for record in raw.split(_RECORD_SEPARATOR):
        if _FIELD_SEPARATOR not in record:
            continue
        title, body = record.split(_FIELD_SEPARATOR, 1)
        notes.append({"title": title, "body": body})
    return notes


def list_notes() -> list[dict]:
    script = """
    tell application "Notes"
        set output to ""
        set recSep to ASCII character 30
        set fieldSep to ASCII character 31
        repeat with n in every note
            set output to output & (name of n) & fieldSep & (body of n) & recSep
        end repeat
        return output
    end tell
    """
    return _parse_notes(run_applescript(script))


def create_note(title: str, body: str) -> str:
    script = f"""
    tell application "Notes"
        make new note with properties {{name:{applescript_quote(title)}, body:{applescript_quote(body)}}}
    end tell
    """
    return run_applescript(script)


def search_notes(query: str) -> list[dict]:
    script = f"""
    tell application "Notes"
        set matchingNotes to every note whose name contains {applescript_quote(query)}
        set output to ""
        set recSep to ASCII character 30
        set fieldSep to ASCII character 31
        repeat with n in matchingNotes
            set output to output & (name of n) & fieldSep & (body of n) & recSep
        end repeat
        return output
    end tell
    """
    return _parse_notes(run_applescript(script))
