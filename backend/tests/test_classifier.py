import pytest

from services.task_planning import _route_tier, classify_intent


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("what's my battery level?", "battery_status"),
        ("am I connected to wifi?", "wifi_status"),
        ("how long has my mac been running?", "uptime"),
        ("open Spotify", "open_app"),
        ("quit Spotify", "quit_app"),
        ("quit", "farewell"),
        ("open youtube", "play_youtube"),
        ("play some music", "play_youtube"),
        ("what's on my calendar today?", "check_calendar"),
        ("send an email to alok@example.com", "send_email"),
        ("check my inbox", "read_email"),
        ("create a note called groceries", "create_note"),
        ("list my notes", "list_notes"),
        ("show my reminders", "get_reminders"),
        ("remind me to stretch", "create_reminder"),
        ("run command date", "run_terminal"),
        ("empty the trash", "empty_trash"),
        ("take a screenshot", "screenshot"),
        ("set volume to 40", "set_volume"),
        ("hello there", "greeting"),
        ("tell me a joke", "chat"),
    ],
)
def test_classifier_routes_known_phrases(text, expected):
    assert classify_intent(text) == expected


@pytest.mark.parametrize(
    ("intent", "tier"),
    [
        ("battery_status", "action"),
        ("code", "cloud"),
        ("research", "cloud"),
        ("planning", "cloud"),
        ("chat", "local"),
        ("greeting", "local"),
    ],
)
def test_route_tier(intent, tier):
    assert _route_tier(intent) == tier
