"""Data access for the HR tools.

All SQL in this project uses named parameters (:name) and plain ANSI SQL, so the same
statements run on Databricks SQL and on a local SQLite copy of the data/ CSVs. Date
arithmetic is done in Python, never in SQL, for the same reason.

- DatabricksRepository: the real warehouse (workspace.hr).
- SqliteRepository: loads data/*.csv into memory. Used by the tests and for running the
  API on a laptop without a warehouse.

hr_compensation is never loaded locally and never queried by any tool.
"""
from __future__ import annotations

import csv
import os
import sqlite3
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional, Protocol

TABLES = ["hr_departments", "hr_grades", "hr_positions", "hr_employees", "hr_leave_balances",
          "hr_leave_requests", "hr_budget", "planted_issues"]   # hr_compensation deliberately absent
BOOL_COLUMNS = {"approved_in_plan", "is_hr_team", "is_people_manager"}
NUM_COLUMNS = {"approved_headcount", "min_basic_aed", "mid_basic_aed", "max_basic_aed", "leave_year",
               "annual_entitlement_days", "carried_forward_days", "annual_taken_days", "annual_pending_days",
               "annual_balance_days", "sick_taken_days", "working_days", "fiscal_year", "budget_aed", "actual_aed"}


class Repository(Protocol):
    def query(self, sql: str, params: Optional[dict] = None) -> list[dict]: ...


def plain(value: Any) -> Any:
    """Make warehouse values JSON-friendly: Decimal -> float, date -> ISO string."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    return value


class DatabricksRepository:
    def __init__(self, host: str, http_path: str, token: str, catalog: str = "workspace", schema: str = "hr"):
        self.host, self.http_path, self.token = host, http_path, token
        self.catalog, self.schema = catalog, schema

    def query(self, sql: str, params: Optional[dict] = None) -> list[dict]:
        from databricks import sql as dbsql   # imported lazily so tests don't need the driver
        with dbsql.connect(server_hostname=self.host, http_path=self.http_path, access_token=self.token,
                           catalog=self.catalog, schema=self.schema) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params or {})
                cols = [c[0] for c in cur.description]
                return [{k: plain(v) for k, v in zip(cols, row)} for row in cur.fetchall()]


class SqliteRepository:
    def __init__(self, data_dir: Optional[str] = None):
        data_dir = data_dir or os.path.join(os.path.dirname(__file__), "..", "..", "data")
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        for table in TABLES:
            path = os.path.join(data_dir, f"{table}.csv")
            with open(path, newline="") as f:
                rows = list(csv.DictReader(f))
            cols = list(rows[0].keys())
            self.conn.execute(f"CREATE TABLE {table} ({', '.join(cols)})")
            self.conn.executemany(f"INSERT INTO {table} VALUES ({', '.join('?' for _ in cols)})",
                                  [[self._cast(c, r[c]) for c in cols] for r in rows])

    @staticmethod
    def _cast(col: str, val: str):
        if val == "":
            return None
        if col in BOOL_COLUMNS:
            return 1 if val == "True" else 0
        if col in NUM_COLUMNS:
            return float(val) if "." in val else int(val)
        return val

    def query(self, sql: str, params: Optional[dict] = None) -> list[dict]:
        cur = self.conn.execute(sql, params or {})
        return [dict(r) for r in cur.fetchall()]
