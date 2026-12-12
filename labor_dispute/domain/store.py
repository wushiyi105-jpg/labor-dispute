"""SQLite 持久化：已确认的主张证据矩阵。"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

DEFAULT_DB = "labor_dispute.db"


def db_path() -> Path:
    return Path(os.getenv("LABOR_DISPUTE_DB", DEFAULT_DB)).expanduser()


class MatrixStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or db_path()
        if self.path.parent != Path("."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS matrices (
                    matrix_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    input_sha256 TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(case_id, input_sha256)
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def save(self, record: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO matrices (matrix_id, case_id, input_sha256, record_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(case_id, input_sha256) DO NOTHING
                """,
                (
                    record["matrix_id"],
                    record["case_id"],
                    record["input_sha256"],
                    payload,
                    record["created_at"],
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT record_json FROM matrices WHERE case_id = ? AND input_sha256 = ?",
                (record["case_id"], record["input_sha256"]),
            ).fetchone()
        if not row:
            raise RuntimeError("主张证据矩阵未能持久化")
        return json.loads(row[0])

    def get(self, matrix_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT record_json FROM matrices WHERE matrix_id = ?", (matrix_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def find(self, case_id: str, input_sha256: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn, conn:
            row = conn.execute(
                "SELECT record_json FROM matrices WHERE case_id = ? AND input_sha256 = ?",
                (case_id, input_sha256),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def count(self) -> int:
        with closing(self._connect()) as conn, conn:
            row = conn.execute("SELECT COUNT(*) FROM matrices").fetchone()
        return int(row[0]) if row else 0

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn, conn:
            rows = conn.execute(
                "SELECT record_json FROM matrices ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(row[0]) for row in rows]


__all__ = ["DEFAULT_DB", "MatrixStore", "db_path"]
