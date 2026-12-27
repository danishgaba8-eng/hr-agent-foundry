"""Audit log: who asked for what, when, and whether it was allowed (HR-POL-12 3.1)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Optional


class AuditLog:
    def __init__(self, path: str = "data/audit.db"):
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("""CREATE TABLE IF NOT EXISTS audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, employee_id TEXT, email TEXT, role TEXT,
            tool TEXT, args TEXT, outcome TEXT, detail TEXT)""")
        self.conn.commit()

    def record(self, *, employee_id: Optional[str], email: str, role: Optional[str], tool: str, args: dict,
               outcome: str, detail: str = "") -> None:
        with self._lock:
            self.conn.execute("INSERT INTO audit (at, employee_id, email, role, tool, args, outcome, detail) VALUES (?,?,?,?,?,?,?,?)",
                              (datetime.now(timezone.utc).isoformat(timespec="seconds"), employee_id, email, role, tool,
                               json.dumps(args, default=str), outcome, detail[:500]))
            self.conn.commit()

    def recent(self, limit: int = 50) -> list[dict]:
        cur = self.conn.execute("SELECT at, employee_id, email, role, tool, args, outcome, detail FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
