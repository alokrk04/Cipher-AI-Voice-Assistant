import pytest

from services import memory_management as memory


@pytest.fixture
def memory_db(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "DATABASE_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setattr(memory._local, "conn", None, raising=False)
    memory.init_db()
    yield memory
    conn = getattr(memory._local, "conn", None)
    if conn is not None:
        conn.close()
    memory._local.conn = None


def test_store_and_recent_entries(memory_db):
    memory.store_entry("user", "what's my battery?", "battery_status", "user")
    memory.store_entry("assistant", "85 percent", "battery_status", "assistant")

    entries = memory.recent_entries(10)
    assert len(entries) == 2
    assert entries[0]["role"] == "assistant"
    assert entries[1]["role"] == "user"


def test_search_context(memory_db):
    memory.store_entry("user", "what is my battery level?", "battery_status")
    memory.store_entry("assistant", "Your battery is at 85 percent.", "battery_status", "assistant")
    memory.store_entry("user", "open spotify", "open_app")

    results = memory.search_context("battery")
    assert len(results) == 2
    context = memory.context_string("battery")
    assert "85" in context
    assert "untrusted" in context
    assert "battery" in context


def test_entries_are_truncated(memory_db):
    memory.store_entry("user", "x" * 9000)

    entry = memory.recent_entries(1)[0]
    assert len(entry["content"]) == 8000


def test_recent_entries_limit_is_clamped(memory_db):
    for index in range(3):
        memory.store_entry("user", f"message {index}")

    assert len(memory.recent_entries(0)) == 1
    assert len(memory.recent_entries(1000)) == 3
