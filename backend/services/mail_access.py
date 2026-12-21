from .applescript_bridge import run_applescript
from .applescript_utils import applescript_quote

_RECORD_SEPARATOR = "\x1e"
_FIELD_SEPARATOR = "\x1f"


def _parse_messages(raw: str) -> list[dict]:
    messages = []
    for record in raw.split(_RECORD_SEPARATOR):
        parts = record.split(_FIELD_SEPARATOR)
        if len(parts) < 3:
            continue
        messages.append({
            "subject": parts[0],
            "from": parts[1],
            "body": parts[2],
        })
    return messages


def read_inbox(count: int = 5) -> list[dict]:
    count = max(0, min(int(count), 50))
    script = f"""
    tell application "Mail"
        set unreadMsgs to messages of inbox whose read status is false
        set msgCount to count of unreadMsgs
        if msgCount > {count} then set msgCount to {count}
        set output to ""
        set recSep to ASCII character 30
        set fieldSep to ASCII character 31
        repeat with i from 1 to msgCount
            set msg to item i of unreadMsgs
            set output to output & (subject of msg) & fieldSep & (sender of msg) & fieldSep & (content of msg) & recSep
        end repeat
        return output
    end tell
    """
    return _parse_messages(run_applescript(script))


def send_email(to: str, subject: str, body: str) -> str:
    script = f"""
    tell application "Mail"
        set newMsg to make new outgoing message with properties {{subject:{applescript_quote(subject)}, content:{applescript_quote(body)}, visible:true}}
        tell newMsg
            make new to recipient at end of to recipients with properties {{address:{applescript_quote(to)}}}
            send
        end tell
    end tell
    """
    return run_applescript(script)
