"""Persistent internal actions (SQLite). Internal workflow only: nothing is sent to customers."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

STATUSES = ("proposed", "accepted", "in_progress", "completed", "dismissed")
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "proposed": ("accepted", "dismissed"),
    "accepted": ("in_progress", "dismissed"),
    "in_progress": ("completed", "dismissed"),
    "completed": (),
    "dismissed": ("proposed",),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS internal_actions (
  action_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  scope TEXT NOT NULL CHECK (scope IN ('customer','site','regional')),
  customer_id TEXT, site_id TEXT, governorate TEXT, product TEXT,
  title TEXT NOT NULL, rationale TEXT NOT NULL, priority TEXT NOT NULL,
  status TEXT NOT NULL, source TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '[]',
  data_mode TEXT NOT NULL, created_by TEXT NOT NULL, owner TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS action_events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  action_id TEXT NOT NULL REFERENCES internal_actions(action_id),
  at TEXT NOT NULL, from_status TEXT, to_status TEXT NOT NULL, actor TEXT NOT NULL, note TEXT
);
CREATE INDEX IF NOT EXISTS ix_actions_status ON internal_actions(status);
CREATE INDEX IF NOT EXISTS ix_actions_customer ON internal_actions(customer_id);
PRAGMA user_version = 1;
"""


class ActionError(ValueError):
    pass


class ActionStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        try:
            with con:
                yield con
        finally:
            con.close()

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["evidence"] = json.loads(d.pop("evidence_json"))
        return d

    def create(self, data: dict[str, Any], actor: str) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        action_id = f"IA-{uuid.uuid4().hex[:10].upper()}"
        with self._conn() as con:
            con.execute(
                "INSERT INTO internal_actions (action_id, created_at, updated_at, scope,"
                " customer_id,"
                " site_id, governorate, product, title, rationale, priority, status, source,"
                " evidence_json, data_mode, created_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    action_id,
                    now,
                    now,
                    data["scope"],
                    data.get("customer_id"),
                    data.get("site_id"),
                    data.get("governorate"),
                    data.get("product"),
                    data["title"],
                    data["rationale"],
                    data.get("priority", "medium"),
                    "proposed",
                    data.get("source", "analyst"),
                    json.dumps(data.get("evidence", [])),
                    data.get("data_mode", "synthetic"),
                    actor,
                ),
            )
            con.execute(
                "INSERT INTO action_events (action_id, at, from_status, to_status, actor, note)"
                " VALUES (?,?,?,?,?,?)",
                (action_id, now, None, "proposed", actor, "created"),
            )
        return self.get(action_id)  # type: ignore[return-value]

    def get(self, action_id: str) -> dict[str, Any] | None:
        with closing(sqlite3.connect(self.path)) as con:
            con.row_factory = sqlite3.Row
            row = con.execute(
                "SELECT * FROM internal_actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if row is None:
                return None
            out = self._row(row)
            out["history"] = [
                dict(r)
                for r in con.execute(
                    "SELECT at, from_status, to_status, actor, note FROM action_events "
                    "WHERE action_id=? ORDER BY event_id",
                    (action_id,),
                )
            ]
            return out

    def list(
        self, status: str | None = None, customer_id: str | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        sql, params = "SELECT * FROM internal_actions", []
        conds = []
        if status:
            conds.append("status=?")
            params.append(status)
        if customer_id:
            conds.append("customer_id=?")
            params.append(customer_id)
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY created_at DESC LIMIT ?"
        with closing(sqlite3.connect(self.path)) as con:
            con.row_factory = sqlite3.Row
            return [self._row(r) for r in con.execute(sql, [*params, limit])]

    def transition(
        self,
        action_id: str,
        to_status: str,
        actor: str,
        note: str | None = None,
        owner: str | None = None,
    ) -> dict[str, Any]:
        if to_status not in STATUSES:
            raise ActionError(f"Unknown status '{to_status}'.")
        now = datetime.now(UTC).isoformat()
        with self._conn() as con:
            row = con.execute(
                "SELECT status FROM internal_actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if row is None:
                raise KeyError(action_id)
            if to_status not in TRANSITIONS[row["status"]]:
                raise ActionError(f"Cannot move an action from {row['status']} to {to_status}.")
            con.execute(
                "UPDATE internal_actions SET status=?, updated_at=?, owner=COALESCE(?, owner),"
                " note=COALESCE(?, note) WHERE action_id=?",
                (to_status, now, owner, note, action_id),
            )
            con.execute(
                "INSERT INTO action_events (action_id, at, from_status, to_status, actor, note)"
                " VALUES (?,?,?,?,?,?)",
                (action_id, now, row["status"], to_status, actor, note),
            )
        return self.get(action_id)  # type: ignore[return-value]
