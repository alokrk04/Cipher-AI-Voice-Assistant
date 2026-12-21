"""Persistent CIPHER alerts. Titles are display text only, never commands."""
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

from config import DATABASE_PATH
from services.schedule_time import Schedule

MAX_TASKS = 100


def _connect() -> sqlite3.Connection:
    db = sqlite3.connect(DATABASE_PATH, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def init_tasks() -> None:
    with closing(_connect()) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS cipher_tasks (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              title TEXT NOT NULL,
              due REAL NOT NULL,
              repeat_days INTEGER NOT NULL CHECK (repeat_days IN (0,1,7))
            )
        """)


def add(task: Schedule) -> int:
    with closing(_connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT COUNT(*) FROM cipher_tasks").fetchone()[0] >= MAX_TASKS:
            raise ValueError("Your task list is full. Cancel a task before adding another.")
        cursor = db.execute(
            "INSERT INTO cipher_tasks(title,due,repeat_days) VALUES(?,?,?)",
            (task.title, task.due, task.repeat_days),
        )
        return cursor.lastrowid


def upcoming() -> list[dict]:
    with closing(_connect()) as db:
        return [dict(row) for row in db.execute("SELECT * FROM cipher_tasks ORDER BY due, id")]


def remove(task_id: int) -> bool:
    with closing(_connect()) as db, db:
        return bool(db.execute("DELETE FROM cipher_tasks WHERE id=?", (task_id,)).rowcount)


def acknowledge(task_id: int, due: float, now: float) -> None:
    """Only advance the delivered occurrence. Missed repeats collapse into one alert."""
    if due > now:
        return
    with closing(_connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT repeat_days FROM cipher_tasks WHERE id=? AND due=?", (task_id, due)).fetchone()
        if row is None:
            return
        days = row[0]
        if not days:
            db.execute("DELETE FROM cipher_tasks WHERE id=?", (task_id,))
            return
        start = datetime.fromtimestamp(due)
        elapsed = (datetime.fromtimestamp(now).date() - start.date()).days
        next_time = start + timedelta(days=(elapsed // days) * days)
        if next_time.timestamp() <= now:
            next_time += timedelta(days=days)
        db.execute("UPDATE cipher_tasks SET due=? WHERE id=?", (int(next_time.timestamp()), task_id))
