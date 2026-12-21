import asyncio
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services import calendar_access, system_info, task_planning, task_store, voice_tasks
from services.action_policy import PendingAction
from services.schedule_time import Schedule, parse_schedule

NOW = datetime(2026, 12, 21, 12, 30)  # Monday, computer-local time.


@pytest.fixture()
def tasks(monkeypatch, tmp_path):
    monkeypatch.setattr(task_store, "DATABASE_PATH", str(tmp_path / "tasks.db"))
    task_store.init_tasks()
    return task_store


@pytest.mark.parametrize(("words", "title", "due", "repeat"), [
    ("remind me to call Mom tomorrow at five thirty p.m.", "call Mom", datetime(2026, 12, 22, 17, 30), 0),
    ("remind me tomorrow at 8 AM to exercise", "exercise", datetime(2026, 12, 22, 8), 0),
    ("schedule a task for tomorrow at 9:15 am to read my email", "read my email", datetime(2026, 12, 22, 9, 15), 0),
    ("remind me to eat at noon", "eat", datetime(2026, 12, 22, 12), 0),
    ("remind me to call Dad at 8 pm tomorrow", "call Dad", datetime(2026, 12, 22, 20), 0),
    ("schedule a task to read every Monday at 14:15", "read", NOW.replace(hour=14, minute=15), 7),
    ("remind me every day at 5 pm to train", "train", NOW.replace(hour=17, minute=0), 1),
    ("set a timer for 3 seconds", "Timer", NOW + timedelta(seconds=3), 0),
    ("start a twenty-five minute timer", "Timer", NOW + timedelta(minutes=25), 0),
    ("set a 5-minute timer", "Timer", NOW + timedelta(minutes=5), 0),
    ("remind me in half an hour to leave", "leave", NOW + timedelta(minutes=30), 0),
    ("remind me to stretch in an hour", "stretch", NOW + timedelta(hours=1), 0),
    ("set an alarm for midnight", "Alarm", datetime(2026, 12, 22), 0),
    ("add an Apple reminder to pack next Monday at 9 AM", "pack", datetime(2026, 12, 28, 9), 0),
    ("remind me to buy a birthday gift tomorrow at 4 pm", "buy a birthday gift", datetime(2026, 12, 22, 16), 0),
])
def test_spoken_deadline(words, title, due, repeat):
    schedule = parse_schedule(words, NOW)
    assert schedule == Schedule(title, int(due.timestamp()), repeat)


@pytest.mark.parametrize("words", [
    "schedule a task to sleep",
    "remind me to run at 8",
    "remind me to call Sam yesterday at 10 am",
    "remind me to call Bob today at 8 am",
    "set an alarm for 25:60",
    "set a timer for zero seconds",
    "remind me tomorrow at 26:00 to exercise",
    "remind me to pay on January 15 at 6 pm",
    "remind me to call every other week at 5 pm",
])
def test_invalid_or_ambiguous_does_not_guess(words):
    with pytest.raises(ValueError):
        parse_schedule(words, NOW)


def test_calendar_duration():
    result = parse_schedule("schedule a meeting with Pat tomorrow at 2 pm for 30 minutes", NOW, event=True)
    assert result.duration_minutes == 30
    assert datetime.fromtimestamp(result.due) == datetime(2026, 12, 22, 14)
    assert result.title == "a meeting with Pat"


def test_durable_occurrence_ack(tasks):
    due = int(NOW.timestamp())
    task_id = tasks.add(Schedule("Test", due))
    tasks.init_tasks()
    tasks.acknowledge(task_id, due, due - 1)
    tasks.acknowledge(task_id, due - 1, due)
    assert tasks.upcoming()[0]["title"] == "Test"
    tasks.acknowledge(task_id, due, due)
    tasks.acknowledge(task_id, due, due)
    assert tasks.upcoming() == []


@pytest.mark.parametrize(("days", "expected"), [(1, 17), (7, 21)])
def test_repeat_skips_missed_alerts_without_replaying(tasks, days, expected):
    due = int(NOW.timestamp())
    row_id = tasks.add(Schedule("Water", due, days))
    for _ in range(2):
        tasks.acknowledge(row_id, due, int((NOW + timedelta(days=16)).timestamp()))
    assert datetime.fromtimestamp(tasks.upcoming()[0]["due"]) == NOW + timedelta(days=expected)


def test_dictated_task_stays_data_and_cancel_is_confirmed(tasks, monkeypatch):
    monkeypatch.setattr(task_planning, "prepare_command", Mock(side_effect=AssertionError))
    monkeypatch.setattr(task_planning, "store_entry", Mock(side_effect=AssertionError))
    result = asyncio.run(task_planning.process_intent("In ten minutes, remind me to run command date."))
    assert "Task 1" in result
    assert "run command date" in asyncio.run(task_planning.process_intent("list my tasks"))
    cancel = asyncio.run(task_planning.process_intent("cancel task number one"))
    assert isinstance(cancel, PendingAction)
    assert tasks.upcoming()[0]["due"] > time.time()
    assert "Cancelled" in asyncio.run(task_planning.execute_pending_action(cancel))
    assert not tasks.upcoming()


def test_no_ambiguous_cancellation(tasks):
    tasks.add(Schedule("Lunch", 100))
    tasks.add(Schedule("Lunch", 110))
    assert "single task" in asyncio.run(task_planning.process_intent("cancel task Lunch"))
    assert len(tasks.upcoming()) == 2


@pytest.mark.parametrize(("words", "callee", "title"), [
    ("Add an Apple reminder to read tomorrow at 8 am", "reminder", "read"),
    ("Schedule an event called Review tomorrow at 8 am for 30 minutes", "event", "Review"),
])
def test_apple_actions_are_deferred_and_dated(monkeypatch, words, callee, title):
    monkeypatch.setattr(voice_tasks, "sys", SimpleNamespace(platform="darwin"))
    mock = Mock()
    monkeypatch.setattr(system_info, "create_reminder", mock)
    monkeypatch.setattr(calendar_access, "create_event", mock)
    action = asyncio.run(task_planning.process_intent(words))
    assert isinstance(action, PendingAction)
    assert "8:00 AM" in action.description
    mock.assert_not_called()
    assert "Added" in asyncio.run(task_planning.execute_pending_action(action))
    args = mock.call_args.args
    assert args[0] == title
    assert args[1].date() == (datetime.now() + timedelta(days=1)).date()
    if callee == "event":
        assert args[2] == 30


def test_apple_scripts_use_local_components_and_escape_user_content(monkeypatch):
    monkeypatch.setattr(system_info, "_osascript", lambda script: script)
    monkeypatch.setattr(calendar_access, "run_applescript", lambda script: script)
    for create in (system_info.create_reminder, calendar_access.create_event):
        script = create('Read "the book"', NOW)
        assert 'Read \\"the book\\"' in script
        assert "set time of startDate to 45000" in script
        assert "set day of startDate to 21" in script
        assert "remind me date:startDate" in script or "start date:startDate" in script
