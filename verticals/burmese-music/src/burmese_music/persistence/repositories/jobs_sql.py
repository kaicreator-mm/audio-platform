"""Connection-scoped SQL jobs repository.

This is the first concrete slice carved out of the compatibility SQL store
(P2-05).  :class:`SqlJobs` receives the unit-of-work bound connection plus the
``jobs`` table metadata and never opens its own transactions; the calling
store method owns the transaction boundary (``engine.begin()`` resolves to the
UoW connection inside a unit of work, or a fresh transaction otherwise).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Table, and_, insert, or_, select, update
from sqlalchemy.engine import Connection


class SqlJobs:
    def __init__(self, connection: Connection, jobs: Table) -> None:
        self.connection = connection
        self.jobs = jobs

    @staticmethod
    def decode_job(row: Mapping[str, Any]) -> dict[str, Any]:
        from ..repository import _loads

        value = dict(row)
        value["payload"] = _loads(value.pop("payload_json", None), {})
        value["result"] = _loads(value.pop("result_json", None), None)
        return value

    def create_job(
        self,
        *,
        kind: str,
        queue: str,
        payload: Mapping[str, Any],
        requested_by: str,
        idempotency_key: str,
        correlation_id: str,
        max_attempts: int = 3,
        **_: Any,
    ) -> Mapping[str, Any]:
        from ..repository import _id, _iso, _json, _row

        payload_text = _json(payload)
        payload_hash = __import__("hashlib").sha256(payload_text.encode()).hexdigest()
        found = self.connection.execute(
            select(self.jobs).where(self.jobs.c.idempotency_key == idempotency_key)
        ).first()
        if found:
            existing = self.decode_job(_row(found))
            if existing["payload_hash"] != payload_hash:
                raise RuntimeError("idempotency_conflict")
            return existing
        now = _iso()
        row = {
            "id": _id("job"),
            "kind": kind,
            "queue": queue,
            # The database row is the durable queue. Keeping the initial
            # state as ``created`` lets API/worker recovery pick it up safely.
            "state": "created",
            "idempotency_key": idempotency_key,
            "operation_id": None,
            "payload_hash": payload_hash,
            "payload_json": payload_text,
            "result_json": None,
            "error_code": None,
            "error_message": None,
            "attempt_count": 0,
            "max_attempts": max_attempts,
            "correlation_id": correlation_id,
            "requested_by": requested_by,
            "cancel_requested": False,
            "progress": 0,
            "queued_at": None,
            "started_at": None,
            "finished_at": None,
            "heartbeat_at": None,
            "created_at": now,
            "updated_at": now,
        }
        self.connection.execute(insert(self.jobs).values(**row))
        return self.decode_job(row)

    def get_job(self, job_id: str) -> Mapping[str, Any] | None:
        from ..repository import _row

        found = self.connection.execute(select(self.jobs).where(self.jobs.c.id == job_id)).first()
        return self.decode_job(_row(found)) if found else None

    def list_jobs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        state: str | None = None,
        kind: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        from ..repository import _decode_cursor, _encode_cursor, _row

        stmt = (
            select(self.jobs)
            .order_by(self.jobs.c.created_at.desc(), self.jobs.c.id)
            .limit(limit + 1)
        )
        if cursor:
            cursor_created_at, cursor_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    self.jobs.c.created_at < cursor_created_at,
                    and_(
                        self.jobs.c.created_at == cursor_created_at,
                        self.jobs.c.id > cursor_id,
                    ),
                )
            )
        if state:
            stmt = stmt.where(self.jobs.c.state == state)
        if kind:
            stmt = stmt.where(self.jobs.c.kind == kind)
        rows = [self.decode_job(_row(row)) for row in self.connection.execute(stmt)]
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )
        return page, next_cursor

    def list_dispatchable_jobs(self, *, limit: int) -> Sequence[Mapping[str, Any]]:
        """Eligible-for-dispatch jobs, oldest first, filtered in SQL."""
        from ..repository import _row

        stmt = (
            select(self.jobs)
            .where(
                self.jobs.c.state.in_(["created", "queued"]),
            )
            .order_by(self.jobs.c.created_at.asc(), self.jobs.c.id.asc())
            .limit(limit)
        )
        return [self.decode_job(_row(row)) for row in self.connection.execute(stmt)]

    def list_stale_running_jobs(self, *, cutoff: str, limit: int) -> Sequence[Mapping[str, Any]]:
        """Running jobs whose heartbeat lease expired, oldest first, in SQL."""
        from ..repository import _row

        stmt = (
            select(self.jobs)
            .where(
                self.jobs.c.state == "running",
                self.jobs.c.heartbeat_at.is_not(None),
                self.jobs.c.heartbeat_at <= cutoff,
            )
            .order_by(self.jobs.c.created_at.asc(), self.jobs.c.id.asc())
            .limit(limit)
        )
        return [self.decode_job(_row(row)) for row in self.connection.execute(stmt)]

    def update_job(self, job_id: str, **values: Any) -> Mapping[str, Any]:
        translated = self._translate_values(values)
        translated["updated_at"] = _now_iso()
        self.connection.execute(
            update(self.jobs).where(self.jobs.c.id == job_id).values(**translated)
        )
        return self.get_job(job_id) or {}

    def transition_job(
        self,
        job_id: str,
        *,
        expected_state: str,
        next_state: str,
        patch: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Atomically apply one allowed job transition.

        The conditional ``UPDATE`` is the concurrency boundary used by both
        local and database-polling workers.
        """
        from ..repository import _validate_job_transition

        _validate_job_transition(expected_state, next_state)
        values = dict(patch or {})
        values["state"] = next_state
        translated = self._translate_values(values)
        translated["updated_at"] = _now_iso()
        result = self.connection.execute(
            update(self.jobs)
            .where(self.jobs.c.id == job_id, self.jobs.c.state == expected_state)
            .values(**translated)
        )
        if result.rowcount != 1:
            current = self.connection.execute(
                select(self.jobs.c.state).where(self.jobs.c.id == job_id)
            ).scalar_one_or_none()
            if current is None:
                raise KeyError(job_id)
            raise RuntimeError("state_conflict")
        return self.get_job(job_id) or {}

    def claim_job(self, job_id: str) -> Mapping[str, Any] | None:
        """Claim a queued job exactly once and increment its attempt count."""

        from ..repository import _row, _validate_job_transition

        now = _now_iso()
        row = self.connection.execute(select(self.jobs).where(self.jobs.c.id == job_id)).first()
        if row is None:
            raise KeyError(job_id)
        current = _row(row)
        state = str(current.get("state"))
        if state in {"succeeded", "cancelled", "failed", "running"}:
            return None
        if state == "created":
            # A DB worker may claim a committed create before the API-local
            # executor has transitioned it to queued.
            self.connection.execute(
                update(self.jobs)
                .where(self.jobs.c.id == job_id, self.jobs.c.state == "created")
                .values(state="queued", updated_at=now)
            )
            state = "queued"
        _validate_job_transition(state, "running")
        result = self.connection.execute(
            update(self.jobs)
            .where(self.jobs.c.id == job_id, self.jobs.c.state == "queued")
            .values(
                state="running",
                attempt_count=self.jobs.c.attempt_count + 1,
                progress=5,
                queued_at=current.get("queued_at") or now,
                started_at=now,
                heartbeat_at=now,
                updated_at=now,
            )
        )
        if result.rowcount != 1:
            return None
        return self.get_job(job_id)

    @staticmethod
    def _translate_values(values: Mapping[str, Any]) -> dict[str, Any]:
        from ..repository import _json

        translated: dict[str, Any] = {}
        for key, value in values.items():
            if key == "payload":
                translated["payload_json"] = _json(value)
            elif key == "result":
                translated["result_json"] = _json(value) if value is not None else None
            elif key in {"error", "error_message"}:
                translated["error_message"] = value
            elif key == "error_code":
                translated[key] = value
            elif key in {
                "state",
                "operation_id",
                "attempt_count",
                "cancel_requested",
                "correlation_id",
                "progress",
                "queued_at",
                "started_at",
                "finished_at",
                "heartbeat_at",
            }:
                translated[key] = value
        return translated


def _now_iso() -> str:
    from ..repository import _iso

    return _iso()


__all__ = ["SqlJobs"]
