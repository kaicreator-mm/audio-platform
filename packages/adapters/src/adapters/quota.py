"""Tenant-scoped quota mechanics with no baked-in product limits."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from threading import Lock

from media_core import content_hash


class QuotaError(RuntimeError):
    """Base quota failure."""


class QuotaExceeded(QuotaError):
    """A reservation would exceed the configured tenant limit."""


class QuotaNotConfigured(QuotaError):
    """No explicit limit exists for this tenant/resource pair."""


class ReservationConflict(QuotaError):
    """An operation or reservation was reused with incompatible content."""


class ReservationNotFound(QuotaError):
    """The reservation id is unknown."""


class ReservationState(StrEnum):
    RESERVED = "reserved"
    COMMITTED = "committed"
    RELEASED = "released"


@dataclass(frozen=True, slots=True)
class QuotaSnapshot:
    tenant_id: str
    resource: str
    limit: int
    used: int
    reserved: int

    @property
    def available(self) -> int:
        return self.limit - self.used - self.reserved


@dataclass(frozen=True, slots=True)
class QuotaReservation:
    id: str
    operation_id: str
    tenant_id: str
    resource: str
    amount: int
    state: ReservationState = ReservationState.RESERVED


class QuotaLedger:
    """Structural protocol implemented by in-memory and database ledgers."""

    def configure(self, tenant_id: str, resource: str, limit: int) -> QuotaSnapshot: ...

    def snapshot(self, tenant_id: str, resource: str) -> QuotaSnapshot: ...

    def get_reservation(self, reservation_id: str) -> QuotaReservation: ...

    def reserve(
        self, tenant_id: str, resource: str, operation_id: str, amount: int
    ) -> QuotaReservation: ...

    def commit(self, reservation_id: str) -> QuotaReservation: ...

    def release(self, reservation_id: str) -> QuotaReservation: ...


class InMemoryQuotaLedger(QuotaLedger):
    """Thread-safe reference ledger used by local API/tests."""

    def __init__(self) -> None:
        self._limits: dict[tuple[str, str], int] = {}
        self._used: dict[tuple[str, str], int] = {}
        self._reserved: dict[tuple[str, str], int] = {}
        self._reservations: dict[str, QuotaReservation] = {}
        self._by_operation: dict[str, str] = {}
        self._lock = Lock()

    def configure(self, tenant_id: str, resource: str, limit: int) -> QuotaSnapshot:
        _require_id(tenant_id, "tenant_id")
        _require_id(resource, "resource")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
            raise ValueError("quota limit must be a non-negative integer")
        key = (tenant_id, resource)
        with self._lock:
            used = self._used.get(key, 0)
            reserved = self._reserved.get(key, 0)
            if used + reserved > limit:
                raise QuotaError("new quota limit is below current usage and reservations")
            self._limits[key] = limit
            return self._snapshot_locked(key)

    def snapshot(self, tenant_id: str, resource: str) -> QuotaSnapshot:
        key = (_require_id(tenant_id, "tenant_id"), _require_id(resource, "resource"))
        with self._lock:
            return self._snapshot_locked(key)

    def reserve(
        self, tenant_id: str, resource: str, operation_id: str, amount: int
    ) -> QuotaReservation:
        tenant_id = _require_id(tenant_id, "tenant_id")
        resource = _require_id(resource, "resource")
        operation_id = _require_id(operation_id, "operation_id")
        _require_amount(amount)
        key = (tenant_id, resource)
        reservation_id = "quota-reservation:" + content_hash(
            {
                "schema": "apx.quota-reservation/v1",
                "operation_id": operation_id,
                "tenant_id": tenant_id,
                "resource": resource,
            }
        )
        with self._lock:
            prior_id = self._by_operation.get(operation_id)
            if prior_id is not None:
                prior = self._reservations[prior_id]
                if (
                    prior.tenant_id != tenant_id
                    or prior.resource != resource
                    or prior.amount != amount
                ):
                    raise ReservationConflict(
                        f"operation {operation_id!r} was reused with different quota content"
                    )
                return prior
            if key not in self._limits:
                raise QuotaNotConfigured(f"no quota configured for {tenant_id}/{resource}")
            snapshot = self._snapshot_locked(key)
            if amount > snapshot.available:
                raise QuotaExceeded(
                    f"{tenant_id}/{resource} has {snapshot.available} units available; "
                    f"requested {amount}"
                )
            reservation = QuotaReservation(
                reservation_id, operation_id, tenant_id, resource, amount
            )
            self._reservations[reservation_id] = reservation
            self._by_operation[operation_id] = reservation_id
            self._reserved[key] = self._reserved.get(key, 0) + amount
            return reservation

    def get_reservation(self, reservation_id: str) -> QuotaReservation:
        reservation_id = _require_id(reservation_id, "reservation_id")
        with self._lock:
            try:
                return self._reservations[reservation_id]
            except KeyError as exc:
                raise ReservationNotFound(reservation_id) from exc

    def commit(self, reservation_id: str) -> QuotaReservation:
        return self._finish(reservation_id, ReservationState.COMMITTED)

    def release(self, reservation_id: str) -> QuotaReservation:
        return self._finish(reservation_id, ReservationState.RELEASED)

    def _finish(self, reservation_id: str, state: ReservationState) -> QuotaReservation:
        reservation_id = _require_id(reservation_id, "reservation_id")
        with self._lock:
            try:
                prior = self._reservations[reservation_id]
            except KeyError as exc:
                raise ReservationNotFound(reservation_id) from exc
            if prior.state is state:
                return prior
            if prior.state is not ReservationState.RESERVED:
                raise ReservationConflict(
                    f"reservation {reservation_id!r} is already {prior.state.value}"
                )
            key = (prior.tenant_id, prior.resource)
            self._reserved[key] -= prior.amount
            if state is ReservationState.COMMITTED:
                self._used[key] = self._used.get(key, 0) + prior.amount
            updated = QuotaReservation(
                prior.id,
                prior.operation_id,
                prior.tenant_id,
                prior.resource,
                prior.amount,
                state,
            )
            self._reservations[reservation_id] = updated
            return updated

    def _snapshot_locked(self, key: tuple[str, str]) -> QuotaSnapshot:
        try:
            limit = self._limits[key]
        except KeyError as exc:
            raise QuotaNotConfigured(f"no quota configured for {key[0]}/{key[1]}") from exc
        return QuotaSnapshot(
            tenant_id=key[0],
            resource=key[1],
            limit=limit,
            used=self._used.get(key, 0),
            reserved=self._reserved.get(key, 0),
        )


def _require_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{name} must be a non-empty string without surrounding whitespace")
    return value


def _require_amount(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("quota amount must be a positive integer")
    return value
