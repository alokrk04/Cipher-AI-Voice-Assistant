"""Local task, timer and Calendar commands. Handle these before broad keyword routing."""
import asyncio
import re
import sys
import time
from datetime import datetime

from services import calendar_access, system_info, task_store
from services.action_policy import PendingAction
from services.schedule_time import describe, number, parse_schedule


def schedule_intent(text: str) -> str | None:
    lower = text.lower().strip(" ?.!")
    if re.match(r"^(?:add|set|create|make|schedule) (?:an? )?apple reminder\b", lower):
        return "apple_reminder"
    if re.match(r"^(?:cancel|delete|remove|complete|finish|mark) (?:my |the )?(?:task|timer|alarm|reminder)\b", lower):
        return "cancel_task"
    if re.match(r"^(?:list|read|show|check|tell|what|when|do i have|my)\b", lower) and re.search(
        r"\b(tasks?|timers?|alarms?|scheduled reminders|cipher reminders|to[ -]?do list)\b", lower
    ):
        return "list_tasks"
    if re.match(r"^(?:remind me|(?:set|schedule|add|create|make|start) (?:a |an |my )?(?:new )?(?:task|reminder|alarm|timer))\b", lower):
        # Undated Apple Reminders are still supported. Never feed their title back to the classifier.
        if re.match(r"^(?:remind me|(?:add|create|make|set) (?:a )?reminder)\b", lower) and not re.search(
            r"\b(?:at|in|every|tomorrow|today|on|daily|next|after|tonight|later|morning|evening|am|pm|noon|midnight|\w+day|\d+)\b", lower
        ):
            return "create_reminder"
        return "schedule_task"
    if re.match(r"^(?:set|start|create) (?:a |an )?.{1,40} timer\b", lower):
        return "schedule_task"
    if re.match(r"^(?:schedule\b|(?:create|add|make|set up) (?:a |an |my )?(?:calendar event|event|meeting|appointment))\b", lower):
        return "create_event" if re.search(r"\b(event|meeting|appointment|calendar)\b", lower) else "schedule_task"
    if re.match(r"^(?:my schedule|(?:show|tell|read|what|check).*\b(?:my schedule|on (?:the )?schedule))\b", lower):
        return "list_tasks"
    return None


def _summary(row: dict) -> str:
    return f"Task {row['id']}, {row['title']}, {describe(row['due'], row['repeat_days'])}"


async def _cancel(text: str, rows: list[dict]) -> str | PendingAction:
    match = re.search(r"\b(task|timer|alarm|reminder)\b\s*(?:number |called |named |#)?(.*)", text, re.I)
    kind, key = match[1].lower(), re.sub(r" done$", "", match[2], flags=re.I).strip().lower()
    if kind in ("timer", "alarm"):
        rows = [r for r in rows if r["title"].lower() == kind]
    if key:
        try:
            task_id = number(key)
            rows = [r for r in rows if r["id"] == task_id]
        except ValueError:
            rows = [r for r in rows if r["title"].lower() == key]
    if len(rows) != 1:
        return "I couldn't identify a single task. Say 'list my tasks', then 'cancel task' and its number."
    task = rows[0]

    async def remove():
        if await asyncio.to_thread(task_store.remove, task["id"]):
            return f"Cancelled task {task['id']}."
        return "That task has already ended."

    return PendingAction("cancel_task", "cancel_task", f"Cancel {_summary(task)}?", remove)


async def handle_schedule(intent: str, text: str) -> str | PendingAction:
    if intent in {"list_tasks", "cancel_task"}:
        rows = await asyncio.to_thread(task_store.upcoming)
        if not rows:
            return "You have no scheduled CIPHER tasks."
        if intent == "cancel_task":
            return await _cancel(text, rows)
        return f"You have {len(rows)} scheduled. " + ". ".join(_summary(r) for r in rows[:8]) + "."

    event = intent == "create_event"
    native = intent == "apple_reminder"
    if native and sys.platform != "darwin":
        return "Apple Reminders requires macOS. Say 'remind me' with a time to set a CIPHER alert."
    if event and sys.platform != "darwin":
        return "Apple Calendar is available on macOS. For a local alert, say 'remind me' with a time."
    try:
        now = datetime.now()
        task = parse_schedule(text, now, event=event)
        when = describe(task.due, task.repeat_days)
        if native and task.repeat_days:
            return "Use 'remind me' for a repeating CIPHER task. Apple reminders here are one-time only."
        if not event and not native:
            task_id = await asyncio.to_thread(task_store.add, task)
            if task.title == "Timer":
                seconds = round(task.due - now.timestamp())
                for size, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
                    if seconds % size == 0:
                        count = seconds // size
                        return f"Timer {task_id} started for {count} {name}{'s' if count != 1 else ''}."
            return f"Task {task_id}. I'll remind you about {task.title}, {when}."
    except ValueError as exc:
        return str(exc)

    async def create():
        if task.due <= time.time():
            return "That time has passed. Please choose a later time."
        if native:
            await asyncio.to_thread(system_info.create_reminder, task.title, datetime.fromtimestamp(task.due))
            return f"Added {task.title} to Apple Reminders for {when}."
        await asyncio.to_thread(
            calendar_access.create_event, task.title, datetime.fromtimestamp(task.due), task.duration_minutes,
        )
        return f"Added {task.title} to Calendar for {when}."

    if native:
        return PendingAction(intent, intent, f"Add {task.title} to Apple Reminders {when}?", create)
    return PendingAction(intent, intent,
                         f"Add {task.title} to Apple Calendar {when} for {task.duration_minutes} minutes?", create)
