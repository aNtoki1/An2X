from pathlib import Path
import sqlite3
import json
from datetime import datetime, timezone
from contextlib import contextmanager

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "an2x.sqlite3"

@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def initialize():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                agent TEXT NOT NULL,
                created_at TEXT NOT NULL,
                task_id TEXT,
                sources TEXT NOT NULL DEFAULT '[]'
            )
        """)
        message_columns = {row["name"] for row in db.execute("PRAGMA table_info(messages)")}
        if "task_id" not in message_columns:
            db.execute("ALTER TABLE messages ADD COLUMN task_id TEXT")
        if "sources" not in message_columns:
            db.execute("ALTER TABLE messages ADD COLUMN sources TEXT NOT NULL DEFAULT '[]'")
        db.execute("CREATE INDEX IF NOT EXISTS idx_messages_task_id ON messages(task_id)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                requested_agent TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('running', 'completed', 'failed')),
                agents_used TEXT NOT NULL DEFAULT '[]',
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS task_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                event TEXT NOT NULL,
                agent TEXT,
                details TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_task_events_task_id ON task_events(task_id, id)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS code_proposals (
                id TEXT PRIMARY KEY,
                summary TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('pending', 'applied')),
                context_paths TEXT NOT NULL,
                edits TEXT NOT NULL,
                created_at TEXT NOT NULL,
                applied_at TEXT
            )
        """)

def add_message(role: str, content: str, agent: str, task_id: str | None = None,
                sources: list[dict] | None = None):
    with connect() as db:
        db.execute(
            "INSERT INTO messages(role, content, agent, created_at, task_id, sources) VALUES (?, ?, ?, ?, ?, ?)",
            (role, content, agent, datetime.now(timezone.utc).isoformat(), task_id,
             json.dumps(sources or [], ensure_ascii=False))
        )

def get_messages(limit: int = 60):
    with connect() as db:
        rows = db.execute(
            "SELECT role, content, agent, created_at, task_id, sources FROM messages ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
    messages = []
    for row in reversed(rows):
        item = dict(row)
        item["sources"] = json.loads(item["sources"] or "[]")
        messages.append(item)
    return messages

def clear_messages():
    with connect() as db:
        db.execute("DELETE FROM messages")

def create_task(task_id: str, requested_agent: str):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            "INSERT INTO tasks(id, requested_agent, status, created_at, updated_at) VALUES (?, ?, 'running', ?, ?)",
            (task_id, requested_agent, now, now),
        )

def set_task_status(task_id: str, status: str, agents_used: list[str] | None = None, error: str | None = None):
    now = datetime.now(timezone.utc).isoformat()
    with connect() as db:
        db.execute(
            "UPDATE tasks SET status = ?, agents_used = ?, error = ?, updated_at = ? WHERE id = ?",
            (status, json.dumps(agents_used or []), error, now, task_id),
        )

def add_task_event(task_id: str, event: str, agent: str | None = None, details: dict | None = None):
    with connect() as db:
        db.execute(
            "INSERT INTO task_events(task_id, event, agent, details, created_at) VALUES (?, ?, ?, ?, ?)",
            (task_id, event, agent, json.dumps(details or {}, ensure_ascii=False), datetime.now(timezone.utc).isoformat()),
        )

def get_tasks(limit: int = 30):
    with connect() as db:
        rows = db.execute(
            "SELECT id, requested_agent, status, agents_used, error, created_at, updated_at "
            "FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    tasks = []
    for row in rows:
        item = dict(row)
        item["agents_used"] = json.loads(item["agents_used"])
        tasks.append(item)
    return tasks

def get_task(task_id: str):
    with connect() as db:
        row = db.execute(
            "SELECT id, requested_agent, status, agents_used, error, created_at, updated_at "
            "FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        if row is None:
            return None
        events = db.execute(
            "SELECT event, agent, details, created_at FROM task_events WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
    task = dict(row)
    task["agents_used"] = json.loads(task["agents_used"])
    task["events"] = [
        {**dict(event), "details": json.loads(event["details"])} for event in events
    ]
    return task

def create_code_proposal(proposal_id: str, summary: str, context_paths: list[str], edits: list[dict]):
    with connect() as db:
        db.execute(
            "INSERT INTO code_proposals(id, summary, status, context_paths, edits, created_at) "
            "VALUES (?, ?, 'pending', ?, ?, ?)",
            (proposal_id, summary, json.dumps(context_paths), json.dumps(edits, ensure_ascii=False),
             datetime.now(timezone.utc).isoformat()),
        )

def get_code_proposal(proposal_id: str):
    with connect() as db:
        row = db.execute(
            "SELECT id, summary, status, context_paths, edits, created_at, applied_at "
            "FROM code_proposals WHERE id = ?", (proposal_id,)
        ).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["context_paths"] = json.loads(item["context_paths"])
    item["edits"] = json.loads(item["edits"])
    return item

def mark_code_proposal_applied(proposal_id: str):
    with connect() as db:
        db.execute(
            "UPDATE code_proposals SET status = 'applied', applied_at = ? "
            "WHERE id = ? AND status = 'pending'",
            (datetime.now(timezone.utc).isoformat(), proposal_id),
        )
