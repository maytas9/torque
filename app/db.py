import json
import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.getenv("TORQUE_DB_PATH", "data/history.db")


def _connect():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                sources_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def save_entry(question, answer, sources):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO history (question, answer, sources_json, created_at) VALUES (?, ?, ?, ?)",
            (question, answer, json.dumps(sources, ensure_ascii=False), now),
        )
        return cur.lastrowid


def list_entries(limit=30):
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, question, answer, sources_json, created_at FROM history ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "question": r["question"],
            "answer": r["answer"],
            "sources": json.loads(r["sources_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def delete_entry(entry_id):
    with _connect() as conn:
        cur = conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
        return cur.rowcount > 0


def clear_entries():
    with _connect() as conn:
        conn.execute("DELETE FROM history")
