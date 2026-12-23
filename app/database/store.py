"""작업 상태, 승인, 외부 작업 장부를 보관하는 작은 SQLite 저장소."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from threading import RLock
from datetime import datetime, timezone
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    """운영 DB로 교체 가능한 내부 상태 저장소. 기본값은 테스트용 메모리 DB다."""

    def __init__(self, path: str = ":memory:") -> None:
        self.connection = sqlite3.connect(path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.lock = RLock()
        self._in_transaction = False
        self._create_schema()

    def _create_schema(self) -> None:
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
            thread_id TEXT NOT NULL UNIQUE, mode TEXT NOT NULL, status TEXT NOT NULL,
            payload TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reviews (
            review_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, stage TEXT NOT NULL,
            target_hash TEXT NOT NULL, request_id TEXT UNIQUE, actor_id TEXT,
            action TEXT, payload TEXT, decided_at TEXT
        );
        CREATE TABLE IF NOT EXISTS operations (
            operation_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, kind TEXT NOT NULL,
            status TEXT NOT NULL, provider_task_id TEXT, result TEXT
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            event_id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
            event_type TEXT NOT NULL, outcome TEXT NOT NULL, payload TEXT NOT NULL,
            occurred_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS decision_receipts (
            request_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, actor_id TEXT NOT NULL,
            request TEXT NOT NULL, response TEXT NOT NULL
        );
        """)
        self._commit()

    def _commit(self) -> None:
        if not self._in_transaction:
            self.connection.commit()

    @contextmanager
    def transaction(self):
        """한 연결의 스레드와 다른 연결의 쓰기를 직렬화하고 전이 전체를 롤백한다."""
        with self.lock:
            self.connection.execute("BEGIN IMMEDIATE")
            self._in_transaction = True
            try:
                yield
                self.connection.commit()
            except BaseException:
                self.connection.rollback()
                raise
            finally:
                self._in_transaction = False

    def receipt(self, request_id: str):
        row = self.connection.execute(
            "SELECT * FROM decision_receipts WHERE request_id=?", (request_id,)
        ).fetchone()
        return dict(row) if row else None

    def save_receipt(self, request_id: str, job_id: str, actor_id: str, request: dict, response: dict):
        self.connection.execute("INSERT INTO decision_receipts VALUES (?, ?, ?, ?, ?)",
                                (request_id, job_id, actor_id, self._json(request), self._json(response)))
        self._commit()

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        for key in ("payload", "result"):
            if result.get(key) is not None:
                result[key] = json.loads(result[key])
        return result

    def create_job(self, *, job_id: str, request_id: str, mode: str, payload: dict[str, Any]) -> dict[str, Any]:
        existing = self.connection.execute("SELECT * FROM jobs WHERE request_id = ?", (request_id,)).fetchone()
        if existing:
            if existing["mode"] != mode or json.loads(existing["payload"])["source_url"] != payload["source_url"]:
                raise ValueError("동일 request_id에 다른 작업 내용 사용")
            return self._row(existing)  # type: ignore[return-value]
        self.connection.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (job_id, request_id, job_id, mode, "COLLECTING", self._json(payload), utc_now()))
        self._commit()
        return self.get_job(job_id)  # type: ignore[return-value]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        return self._row(self.connection.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone())

    def update_job(self, job_id: str, *, status: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if payload is None:
            self.connection.execute("UPDATE jobs SET status = ?, updated_at = ? WHERE job_id = ?", (status, utc_now(), job_id))
        else:
            self.connection.execute("UPDATE jobs SET status = ?, payload = ?, updated_at = ? WHERE job_id = ?",
                                    (status, self._json(payload), utc_now(), job_id))
        self._commit()
        job = self.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        return job

    def save_review(self, *, job_id: str, review_id: str, stage: str, target_hash: str,
                    request_id: str | None = None, actor_id: str | None = None,
                    action: str | None = None, payload: dict[str, Any] | None = None) -> None:
        self.connection.execute("""INSERT INTO reviews
            (review_id, job_id, stage, target_hash, request_id, actor_id, action, payload, decided_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (review_id, job_id, stage, target_hash, request_id, actor_id, action,
             self._json(payload) if payload is not None else None, utc_now() if action else None))
        self._commit()

    def get_review(self, job_id: str, review_id: str | None = None) -> dict[str, Any] | None:
        query, args = "SELECT * FROM reviews WHERE job_id = ?", [job_id]
        if review_id:
            query += " AND review_id = ?"
            args.append(review_id)
        query += " ORDER BY rowid DESC LIMIT 1"
        return self._row(self.connection.execute(query, args).fetchone())

    def record_operation(self, *, operation_id: str, job_id: str, kind: str, status: str,
                         provider_task_id: str | None = None, result: dict[str, Any] | None = None) -> dict[str, Any]:
        old = self.connection.execute("SELECT * FROM operations WHERE operation_id = ?", (operation_id,)).fetchone()
        if old:
            return self._row(old)  # type: ignore[return-value]
        self.connection.execute("INSERT INTO operations VALUES (?, ?, ?, ?, ?, ?)",
                                (operation_id, job_id, kind, status, provider_task_id,
                                 self._json(result) if result else None))
        self._commit()
        return self._row(self.connection.execute("SELECT * FROM operations WHERE operation_id = ?", (operation_id,)).fetchone())  # type: ignore[return-value]

    def audit(self, job_id: str, event_type: str, outcome: str, payload: dict[str, Any] | None = None) -> None:
        self.connection.execute("INSERT INTO audit_events(job_id, event_type, outcome, payload, occurred_at) VALUES (?, ?, ?, ?, ?)",
                                (job_id, event_type, outcome, self._json(payload or {}), utc_now()))
        self._commit()

    def audits(self, job_id: str) -> list[dict[str, Any]]:
        return [dict(row) for row in self.connection.execute("SELECT * FROM audit_events WHERE job_id = ? ORDER BY event_id", (job_id,))]
