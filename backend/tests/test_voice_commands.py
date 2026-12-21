import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import websocket
from services import action_policy, mail_access, system_actions, task_planning, task_store, voice_commands
from services.action_policy import PendingAction


@pytest.mark.parametrize(("text", "command"), [
    ("please run command uptime", "uptime"),
    ("run terminal command who am I?", "whoami"),
    ("run command disk space", "df -h /"),
    ("execute command battery status", "pmset -g batt"),
    ("Run Date.", "date"),
])
def test_voice_command_matches_reviewed_arguments(monkeypatch, text, command):
    monkeypatch.setattr(voice_commands, "sys", SimpleNamespace(platform="darwin"))
    execute = AsyncMock(return_value={"success": True, "stdout": "OK"})
    monkeypatch.setattr(system_actions, "execute_terminal", execute)
    action = asyncio.run(task_planning.process_intent(text))
    assert isinstance(action, PendingAction)
    assert command in action.description
    execute.assert_not_called()
    assert asyncio.run(task_planning.execute_pending_action(action)) == "OK"
    execute.assert_awaited_once_with(command)


def test_shortcuts_require_exact_allowlist_entry(monkeypatch):
    monkeypatch.setattr(voice_commands, "ALLOWED_SHORTCUTS", ("Start Work",))
    monkeypatch.setattr(voice_commands, "sys", SimpleNamespace(platform="darwin"))
    run = AsyncMock()
    monkeypatch.setattr(system_actions, "_run_binary", run)
    assert isinstance(voice_commands.prepare_command("run shortcut Start Work then stop"), str)
    assert isinstance(voice_commands.prepare_command("run command date ; extra"), str)
    action = voice_commands.prepare_command("run shortcut start work")
    run.assert_not_called()
    asyncio.run(task_planning.execute_pending_action(action))
    run.assert_awaited_once_with("/usr/bin/shortcuts", "run", "Start Work", timeout=45)


def test_windows_scope(monkeypatch):
    monkeypatch.setattr(voice_commands, "sys", SimpleNamespace(platform="win32"))
    assert isinstance(voice_commands.prepare_command("run command date"), PendingAction)
    assert isinstance(voice_commands.prepare_command("run command battery status"), str)
    assert isinstance(voice_commands.prepare_command("run shortcut Start Work"), str)


def test_email_preview_before_dispatch(monkeypatch):
    mock = Mock()
    monkeypatch.setattr(mail_access, "send_email", mock)
    action = asyncio.run(task_planning.handle_action_intent("send_email",
        "Send an email to alex at example dot com subject Lunch saying See you at noon"))
    assert "alex@example.com" in action.description and "See you at noon" in action.description
    mock.assert_not_called()
    asyncio.run(task_planning.execute_pending_action(action))
    mock.assert_called_once_with("alex@example.com", "Lunch", "See you at noon")


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(task_store, "DATABASE_PATH", str(tmp_path / "isolated.db"))
    task_store.init_tasks()
    monkeypatch.setattr(voice_commands, "sys", SimpleNamespace(platform="darwin"))
    command = AsyncMock(return_value={"success": True, "stdout": "ok"})
    monkeypatch.setattr(system_actions, "execute_terminal", command)
    app = FastAPI()
    app.include_router(websocket.router)
    with TestClient(app) as http:
        with http.websocket_connect("/ws", headers={"origin": "http://localhost:5173"}) as ws:
            yield ws, command


def prompt(ws):
    ws.send_json({"type": "transcript", "text": "run command date"})
    assert ws.receive_json()["state"] == "thinking"
    request = ws.receive_json()
    assert ws.receive_json()["state"] == "idle"
    return {"type": "voice_confirm", "id": request["id"], "code": request["code"]}


def test_spoken_approval_is_single_use_and_survives_agenda_sync(client):
    ws, cmd = client
    approval = prompt(ws)
    ws.send_json({"type": "task_sync"})
    assert ws.receive_json()["type"] == "tasks"
    cmd.assert_not_called()
    ws.send_json(approval)
    assert [ws.receive_json()["type"] for _ in range(4)] == ["state", "fragment", "response", "state"]
    ws.send_json(approval)
    assert ws.receive_json()["type"] == "error"
    cmd.assert_awaited_once_with("date")


@pytest.mark.parametrize("case", ["expired", "wrong_code", "wrong_id", "cancel", "missing_code"])
def test_wrong_or_expired_approval_never_runs(client, case, monkeypatch):
    ws, cmd = client
    message = prompt(ws)
    if case == "expired":
        monkeypatch.setattr(action_policy, "CONFIRMATION_TTL_SECONDS", 0)
    elif case == "wrong_code":
        message["code"] = "00"
    elif case == "wrong_id":
        message["id"] = "other"
    elif case == "missing_code":
        del message["code"]
    else:
        ws.send_json({"type": "cancel", "id": message["id"]})
        assert ws.receive_json()["type"] == "cancelled"
        assert ws.receive_json()["state"] == "idle"
    ws.send_json(message)
    assert ws.receive_json()["type"] == "error"
    cmd.assert_not_called()


def test_browser_search_is_a_query_parameter(monkeypatch):
    monkeypatch.setattr(voice_commands, "sys", SimpleNamespace(platform="darwin"))
    mock = AsyncMock()
    monkeypatch.setattr(system_actions, "_run_binary", mock)
    asyncio.run(task_planning.process_intent("Search Google for work & calendar"))
    mock.assert_awaited_once_with("/usr/bin/open", "https://www.google.com/search?q=work+%26+calendar")
