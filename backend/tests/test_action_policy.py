import shlex

import pytest

from services import action_policy
from services.action_policy import PendingAction, UnsafeCommandError, validate_terminal_command


@pytest.mark.parametrize(
    "command",
    [
        "date",
        "date +%Y-%m-%d",
        "uptime",
        "df -h /",
        "whoami",
        "sw_vers",
        "pmset -g batt",
    ],
)
def test_allows_configured_commands(command):
    argv = validate_terminal_command(command)
    assert argv == shlex.split(command)


@pytest.mark.parametrize(
    "command",
    [
        "",
        "   ",
        "rm -rf /",
        "date; rm -rf /",
        "date && whoami",
        "date || whoami",
        "date | cat",
        "date > /tmp/out",
        "date\nwhoami",
        "date\rwhoami",
        "/bin/date",
        "./date",
    ],
)
def test_rejects_unsafe_or_unlisted_commands(command):
    with pytest.raises(UnsafeCommandError):
        validate_terminal_command(command)


@pytest.mark.parametrize("command", ["date $(whoami)", "pmset sleepnow", "date 01010101", "df /tmp"])
def test_rejects_unreviewed_arguments(command):
    with pytest.raises(UnsafeCommandError):
        validate_terminal_command(command)


def test_pending_action_expires(monkeypatch):
    monkeypatch.setattr(action_policy, "CONFIRMATION_TTL_SECONDS", 0)

    async def execute():
        return "done"

    pending = PendingAction(
        intent="run_terminal",
        action="run_terminal",
        description="Run date",
        execute=execute,
    )
    assert pending.is_expired()
    assert pending.id
