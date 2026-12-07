import json
import os
import sqlite3
from pathlib import Path

DB_PATH = Path("data/torque_fts.db")


def build():
    chunks = [json.loads(line) for line in open("data/chunks.jsonl", encoding="utf-8")]
    print("chunks loaded:", len(chunks), flush=True)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = DB_PATH.with_suffix(".db.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(tmp_path)
    conn.execute("""
        CREATE VIRTUAL TABLE mining_laws USING fts5(
            id UNINDEXED,
            doc UNINDEXED,
            title,
            text,
            version UNINDEXED,
            page_start UNINDEXED,
            page_end UNINDEXED,
            tokenize='porter unicode61'
        )
    """)

    rows = [
        (
            c["id"],
            c["doc"],
            c["title"],
            c["text"],
            c.get("version", ""),
            int(c["page_start"]),
            int(c["page_end"]),
        )
        for c in chunks
    ]
    conn.executemany(
        "INSERT INTO mining_laws (id, doc, title, text, version, page_start, page_end) VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.execute("INSERT INTO mining_laws(mining_laws) VALUES('optimize')")
    conn.commit()
    count = conn.execute("SELECT COUNT(*) FROM mining_laws").fetchone()[0]
    conn.close()

    os.replace(tmp_path, DB_PATH)
    print("chunks stored in database:", count, flush=True)


if __name__ == "__main__":
    build()
