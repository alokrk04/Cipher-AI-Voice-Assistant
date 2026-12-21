"""Parse a small, explicit English time grammar in the computer's local timezone."""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

_SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WEEK = "monday tuesday wednesday thursday friday saturday sunday".split()
_WORDS = "|".join(_SMALL)
_TEN = "|".join(_TENS)
_NUMBER = rf"(?:\d{{1,5}}|an?|{_WORDS}|(?:{_TEN})(?:[ -](?:{_WORDS}))?)"
_SPAN = rf"{_NUMBER}[ -](?:second|minute|hour|day)s?"
_DAY = rf"(?:today|tomorrow|daily|every day|(?:(?:next|every) )?(?:{'|'.join(_WEEK)}))"
_CLOCK = rf"(?:noon|midnight|(?:{_NUMBER})(?::[0-9]{{2}}|\s+(?:{_NUMBER}))?\s*(?:[ap]\.?\s*m\.?)?)"
_WHEN = re.compile(
    rf"(?<!\S)(?:in (?P<span>{_SPAN})|(?:(?:on |for )?(?P<before>{_DAY}) )?"
    rf"(?:at |for )?(?P<clock>{_CLOCK})(?: (?:on )?(?P<after>{_DAY}))?)(?= to |$)",
    re.I,
)
HELP = "Please include a time. Try 'remind me to stretch in ten minutes' or 'schedule a task to call Alex tomorrow at 5 PM'."


@dataclass(frozen=True)
class Schedule:
    title: str
    due: float
    repeat_days: int = 0
    duration_minutes: int = 60


def number(value: str) -> int:
    value = value.lower().replace("-", " ")
    if value.isdecimal():
        return int(value)
    if value in ("a", "an"):
        return 1
    if value in _SMALL:
        return _SMALL.index(value)
    tens, _, units = value.partition(" ")
    if tens in _TENS and (not units or units in _SMALL[1:10]):
        return 10 * (_TENS.index(tens) + 2) + (_SMALL.index(units) if units else 0)
    raise ValueError("Please say the number again.")


def _seconds(span: str) -> int:
    match = re.fullmatch(rf"({_NUMBER})[ -](second|minute|hour|day)s?", span, re.I)
    if not match:
        raise ValueError(HELP)
    amount, unit = match.groups()
    seconds = number(amount) * {"second": 1, "minute": 60, "hour": 3600, "day": 86400}[unit.lower()]
    if not 1 <= seconds <= 366 * 86400:
        raise ValueError("Choose a duration between one second and 366 days.")
    return seconds


def _read_clock(value: str) -> tuple[int, int]:
    value = value.lower().strip()
    if value in ("noon", "midnight"):
        return (12 if value == "noon" else 0), 0
    suffix = re.search(r"([ap])\.?\s*m\.?$", value)
    raw = value[:suffix.start()].strip() if suffix else value
    parts = re.split(r"[: ]", raw, maxsplit=1)
    hour = number(parts[0])
    minute = number(parts[1]) if len(parts) > 1 else 0
    if minute > 59 or hour > 23 or (suffix and not 1 <= hour <= 12):
        raise ValueError("That time isn't valid. Please say the hour and minutes again.")
    if suffix:
        hour = hour % 12 + (12 if suffix[1] == "p" else 0)
    elif ":" not in raw:
        raise ValueError("Please say AM or PM, or use a 24 hour time like 17:30.")
    return hour, minute


def _deadline(when: re.Match, now: datetime) -> tuple[float, int]:
    if when["span"]:
        return round(now.timestamp(), 3) + _seconds(when["span"]), 0
    if when["before"] and when["after"]:
        raise ValueError("Please give only one day.")
    day = (when["before"] or when["after"] or "").lower()
    hour, minute = _read_clock(when["clock"])
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    repeat = 0
    if day == "tomorrow":
        target += timedelta(days=1)
    elif day == "today":
        if target <= now:
            raise ValueError("That time has already passed today.")
    elif not day or day in ("every day", "daily"):
        repeat = 1 if day else 0
        if target <= now:
            target += timedelta(days=1)
    else:
        offset = (_WEEK.index(day.split()[-1]) - now.weekday()) % 7
        if offset == 0 and (day.startswith("next ") or target <= now):
            offset = 7
        target += timedelta(days=offset)
        repeat = 7 if day.startswith("every ") else 0
    due = int(target.timestamp())
    if datetime.fromtimestamp(due) != target:
        raise ValueError("That time doesn't exist locally. Please choose another time.")
    return due, repeat


def parse_schedule(text: str, now: datetime, *, event: bool = False) -> Schedule:
    raw = " ".join(text.strip(" .?!").replace(",", " ").split())
    raw = re.sub(r"\beach day\b", "every day", raw, flags=re.I)
    raw = re.sub(r"\bin the morning\b", "AM", raw, flags=re.I)
    raw = re.sub(r"\bin the (?:afternoon|evening)\b", "PM", raw, flags=re.I)
    raw = re.sub(r"\bhalf an hour\b", "30 minutes", raw, flags=re.I)
    raw = re.sub(r"\b(?:an? )?apple reminder\b", "a reminder", raw, count=1, flags=re.I)
    duration = 60
    if event:
        match = re.search(rf" for ({_SPAN})$", raw, re.I)
        if match:
            seconds = _seconds(match[1])
            if seconds % 60 or seconds > 86400:
                raise ValueError("Give an event duration in whole minutes, up to one day.")
            duration = seconds // 60
            raw = raw[:match.start()]
    timer = re.fullmatch(rf"(?:set |start |create )?(?:an? )?(?:timer (?:for )?({_SPAN})|({_SPAN}) timer)", raw, re.I)
    if timer:
        return Schedule("Timer", round(now.timestamp(), 3) + _seconds(timer[1] or timer[2]))
    body = re.sub(
        r"^(?:remind me|(?:set up|schedule|add|create|make|set|start)\s+"
        r"(?:an? |my )?(?:new )?(?:calendar event|event|task|reminder|alarm|timer)\b|schedule\b)"
        r"(?:\s+(?:called|named|to)\b)?\s*", "", raw, flags=re.I,
    )
    if not event:
        body = re.sub(rf"\b(?:for|after) ({_SPAN})(?= to |$)", r"in \1", body, flags=re.I)
    when = _WHEN.search(body)
    if when is None:
        raise ValueError(HELP)
    if when.start() and when.end() < len(body):
        raise ValueError("Say the time before or after the entire task.")
    title = (body[:when.start()] or body[when.end():]).strip(" ,")
    title = re.sub(r"^(?:to |for |called |named )", "", title, flags=re.I)
    if re.search(
        r"\b(?:today|tomorrow|tonight|yesterday|every|daily|weekly|next week|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
        r"(?:on|for) \d+|in \d+ (?:days?|hours?|minutes?)|"
        r"january|february|march|april|may|june|july|august|september|october|november|december)\b",
        title, re.I,
    ):
        raise ValueError("I couldn't resolve that date. Try tomorrow at 5 PM or every Monday at noon.")
    if not title and re.search(r"\balarm\b", raw, re.I):
        title = "Alarm"
    if not title and re.search(r"\b(?:meeting|appointment)\b", raw, re.I):
        title = "Meeting"
    if not title or len(title) > 180:
        raise ValueError("Give the task a short name, up to 180 characters.")
    due, repeat = _deadline(when, now)
    if event and repeat:
        raise ValueError("For recurring alerts, say 'remind me' followed by the task, day and time.")
    return Schedule(title, due, repeat, duration)


def describe(due: float, repeat_days: int = 0) -> str:
    start = datetime.fromtimestamp(due)
    day = {1: "every day", 7: start.strftime("every %A")}.get(repeat_days, start.strftime("%A, %b %d"))
    return f"{day} at {start.strftime('%I:%M %p').lstrip('0')}"
