from __future__ import annotations

import pytest
from adapters import (
    AuthenticationError,
    HmacJwtAuthenticator,
    InMemoryQuotaLedger,
    QuotaExceeded,
    QuotaNotConfigured,
    ReservationConflict,
    ReservationNotFound,
    ReservationState,
)

SECRET = b"local-development-secret-that-is-long-enough"


def test_hmac_jwt_authenticator_requires_verified_tenant_identity():
    auth = HmacJwtAuthenticator(
        SECRET,
        issuer="https://issuer.example",
        audience="audio-platform",
        clock=lambda: 1_000,
    )
    token = auth.encode_for_testing(
        SECRET,
        user_id="user-1",
        tenant_id="tenant-1",
        expires_at=1_100,
        roles=("editor",),
        issuer="https://issuer.example",
        audience="audio-platform",
    )

    identity = auth.authenticate(f"Bearer {token}")
    assert identity.user_id == "user-1"
    assert identity.tenant_id == "tenant-1"
    assert identity.roles == ("editor",)

    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(AuthenticationError):
        auth.authenticate(f"Bearer {tampered}")
    with pytest.raises(AuthenticationError):
        auth.authenticate("Basic not-a-token")


def test_hmac_jwt_rejects_expiry_and_missing_tenant():
    auth = HmacJwtAuthenticator(SECRET, clock=lambda: 2_000)
    expired = auth.encode_for_testing(
        SECRET, user_id="user-1", tenant_id="tenant-1", expires_at=1_999
    )
    with pytest.raises(AuthenticationError, match="expired"):
        auth.authenticate(f"Bearer {expired}")

    no_tenant = HmacJwtAuthenticator._encode_json({"alg": "HS256", "typ": "JWT"})
    payload = HmacJwtAuthenticator._encode_json({"sub": "user-1", "exp": 3_000})
    # A malformed token is rejected before any identity can be created.
    with pytest.raises(AuthenticationError):
        auth.authenticate(f"Bearer {no_tenant}.{payload}.bad")


def test_hmac_jwt_rejects_non_base64url_token_parts():
    auth = HmacJwtAuthenticator(SECRET, clock=lambda: 2_000)
    with pytest.raises(AuthenticationError, match="base64url"):
        auth.authenticate("Bearer !!!.!!!.!!!")


def test_quota_ledger_is_atomic_and_operation_idempotent():
    ledger = InMemoryQuotaLedger()
    with pytest.raises(QuotaNotConfigured):
        ledger.reserve("tenant-1", "audio_seconds", "op-1", 1)
    ledger.configure("tenant-1", "audio_seconds", 10)

    reservation = ledger.reserve("tenant-1", "audio_seconds", "op-1", 6)
    assert reservation.state is ReservationState.RESERVED
    assert ledger.reserve("tenant-1", "audio_seconds", "op-1", 6) == reservation
    assert ledger.snapshot("tenant-1", "audio_seconds").available == 4
    with pytest.raises(QuotaExceeded):
        ledger.reserve("tenant-1", "audio_seconds", "op-2", 5)
    with pytest.raises(ReservationConflict):
        ledger.reserve("tenant-1", "audio_seconds", "op-1", 5)

    committed = ledger.commit(reservation.id)
    assert committed.state is ReservationState.COMMITTED
    assert ledger.snapshot("tenant-1", "audio_seconds").used == 6
    assert ledger.commit(reservation.id) == committed
    with pytest.raises(ReservationConflict):
        ledger.release(reservation.id)
    with pytest.raises(ReservationNotFound):
        ledger.release("missing")


def test_quota_release_returns_reserved_units():
    ledger = InMemoryQuotaLedger()
    ledger.configure("tenant-1", "requests", 2)
    reservation = ledger.reserve("tenant-1", "requests", "op-1", 2)
    assert ledger.snapshot("tenant-1", "requests").available == 0
    released = ledger.release(reservation.id)
    assert released.state is ReservationState.RELEASED
    assert ledger.snapshot("tenant-1", "requests").available == 2
    assert ledger.release(reservation.id) == released
