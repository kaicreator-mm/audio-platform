"""adapters: contracts for external services. No domain logic."""

from .identity import AuthenticationError, Authenticator, HmacJwtAuthenticator, Identity
from .quota import (
    InMemoryQuotaLedger,
    QuotaError,
    QuotaExceeded,
    QuotaLedger,
    QuotaNotConfigured,
    QuotaReservation,
    QuotaSnapshot,
    ReservationConflict,
    ReservationNotFound,
    ReservationState,
)
from .workflows import (
    EventConflict,
    EventOutbox,
    IdempotentStageStarter,
    InMemoryOutbox,
    OutboxDispatcher,
    StageEvent,
    StageWorkflowStarter,
    TemporalStageStarter,
    UnknownEvent,
)

__all__ = [
    "EventConflict",
    "EventOutbox",
    "IdempotentStageStarter",
    "InMemoryOutbox",
    "OutboxDispatcher",
    "StageEvent",
    "StageWorkflowStarter",
    "TemporalStageStarter",
    "UnknownEvent",
    "AuthenticationError",
    "Authenticator",
    "HmacJwtAuthenticator",
    "Identity",
    "InMemoryQuotaLedger",
    "QuotaError",
    "QuotaExceeded",
    "QuotaLedger",
    "QuotaNotConfigured",
    "QuotaReservation",
    "QuotaSnapshot",
    "ReservationConflict",
    "ReservationNotFound",
    "ReservationState",
]
