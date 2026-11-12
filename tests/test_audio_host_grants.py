"""SC05 host-grant regression: real SQLite ledger, real local source bytes.

Signed grants in these fixtures are issued by a trusted-Host stand-in;
tests do NOT assert that real Windows ACL/SID or external consent was observed.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from audio_kernel.capabilities import (
    AudioCapability,
    CapabilityCategory,
    CapabilityRegistry,
    CapabilityResult,
)
from audio_production import (
    ActionPlan,
    ActionStep,
    AudioArtifactRef,
    AudioOperation,
    CapabilityExecutor,
    ContextSnapshot,
    StepRisk,
)
from audio_production.host_grants import HostGrantIssuer, SqliteHostGrantAdapter

KEY = b"audio-sc05-unit-trusted-issuer-32-byte-minimum"


def _scene(tmp_path: Path, *, transform: bool = False):
    calls: list[tuple[str, str | None]] = []
    name = "test.transform" if transform else "test.probe"

    class Provider:
        def capabilities(self):
            return (
                AudioCapability(
                    name,
                    category=CapabilityCategory.TRANSFORM
                    if transform
                    else CapabilityCategory.PROBE,
                    provider="host-grants-test",
                    destructive=False,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            calls.append((capability_id, source_uri))
            return CapabilityResult(capability_id, payload={"checked": True})

    registry = CapabilityRegistry()
    registry.register(Provider())
    source = tmp_path / "source.wav"
    source.write_bytes(b"actual-local-audio-input\x00" * 20)
    digest = "sha256:" + hashlib.sha256(source.read_bytes()).hexdigest()
    operation = AudioOperation(
        operation_id="op.host.1",
        operation_kind="source_inspection",
        goal="Test authorized source",
        input_artifacts=(AudioArtifactRef("src", str(source), content_hash=digest),),
        harness_snapshot_id="snapshot-rev.1",
        requested_capabilities=(name,),
        context=ContextSnapshot("context.1"),
    )
    step = ActionStep(
        "step.1",
        name,
        "src",
        parameters={"strict": True},
        risk=StepRisk.LOW,
        requires_approval=False,
    )
    plan = ActionPlan("plan.1", operation.operation_id, (step,), "test")
    return registry, operation, plan, step, calls, source


def _grant(operation, plan, step, *, approved=False, expires_minutes=5, principal="host-user"):
    return HostGrantIssuer(KEY).issue(
        operation,
        plan,
        step,
        operation.input_artifacts[0],
        verified_principal_id=principal,
        expires_at=(datetime.now(UTC) + timedelta(minutes=expires_minutes)).isoformat(),
        human_approved=approved,
    )


def _adapter(tmp_path):
    return SqliteHostGrantAdapter(KEY, tmp_path / "host-authority.sqlite3", "host-user")


def _run(registry, operation, plan, adapter=None, grant=None, approve=None):
    return CapabilityExecutor(registry, host_authorization=adapter).execute(
        operation,
        plan,
        approve=approve,
        grants=None if grant is None else {plan.steps[0].step_id: grant},
    )


def test_low_probe_requires_trusted_host_grant_even_with_boolean_callback(tmp_path):
    registry, operation, plan, _, calls, _ = _scene(tmp_path)
    denied = _run(registry, operation, plan, approve=lambda _: True)
    assert denied.status == "blocked"
    assert denied.outcomes[0].status == "HOST_GRANT_REQUIRED"
    assert calls == []
    # A forged/caller-supplied grant without a configured Host adapter has no authority.
    grant = _grant(operation, plan, plan.steps[0])
    denied_again = _run(registry, operation, plan, grant=grant, approve=lambda _: True)
    assert denied_again.outcomes[0].status == "HOST_GRANT_REQUIRED"
    assert calls == []


def test_signed_local_host_grant_binds_bytes_and_consumes_once_durably(tmp_path):
    registry, operation, plan, step, calls, _ = _scene(tmp_path)
    adapter = _adapter(tmp_path)
    grant = _grant(operation, plan, step)
    approved_digest = operation.input_artifacts[0].content_hash
    observed: list[str] = []
    dispatch_paths: list[str] = []

    class CapturingProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    "test.probe",
                    category=CapabilityCategory.PROBE,
                    provider="host-grants-test",
                    destructive=False,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            assert source_uri is not None
            dispatch_paths.append(source_uri)
            observed.append("sha256:" + hashlib.sha256(Path(source_uri).read_bytes()).hexdigest())
            calls.append((capability_id, source_uri))
            return CapabilityResult(capability_id, payload={"checked": True})

    registry = CapabilityRegistry()
    registry.register(CapturingProvider())
    success = _run(registry, operation, plan, adapter, grant)
    assert success.status == "succeeded"
    assert success.outcomes[0].status == "succeeded"
    assert success.outcomes[0].host_receipt_id
    assert len(success.outcomes[0].host_receipt_id) == 64
    # The Provider must read the Host snapshot, never the caller's mutable path,
    # and the bytes it observes at dispatch must match the granted digest.
    assert len(calls) == 1
    assert dispatch_paths[0] != operation.input_artifacts[0].uri
    assert observed == [approved_digest]
    # The snapshot exists only for the duration of the effect.
    assert not list((tmp_path / "grant_snapshots").iterdir())
    # Reopen the actual SQLite file as a new adapter: replay is still denied.
    reopened = _adapter(tmp_path)
    replay = _run(registry, operation, plan, reopened, grant)
    assert replay.status == "blocked"
    assert replay.outcomes[0].status == "HOST_GRANT_REPLAYED"
    assert len(calls) == 1


@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("bad_mac", "HOST_GRANT_INVALID"),
        ("wrong_principal", "HOST_GRANT_PRINCIPAL_MISMATCH"),
        ("other_operation", "HOST_GRANT_INVALID"),
        ("other_artifact", "HOST_GRANT_INVALID"),
        ("other_harness", "HOST_GRANT_INVALID"),
    ],
)
def test_signed_binding_rejects_counterfeit_or_context_mismatch(tmp_path, mutation, expected):
    registry, operation, plan, step, calls, _ = _scene(tmp_path)
    grant = _grant(operation, plan, step)
    if mutation == "bad_mac":
        grant = replace(grant, signature="0" * 64)
    if mutation == "wrong_principal":
        grant = _grant(operation, plan, step, principal="other-user")
    if mutation == "other_operation":
        grant = replace(grant, operation_id="another-operation")
    if mutation == "other_artifact":
        grant = replace(grant, source_artifact_id="another-artifact")
    if mutation == "other_harness":
        grant = replace(grant, harness_revision="snapshot-rev.2")
    denied = _run(registry, operation, plan, _adapter(tmp_path), grant)
    assert denied.outcomes[0].status == expected
    assert calls == []


def test_signed_plan_and_parameters_mutation_are_denied(tmp_path):
    registry, operation, plan, step, calls, _ = _scene(tmp_path)
    grant = _grant(operation, plan, step)
    forged = replace(plan, steps=(replace(step, parameters={"strict": False}),))
    denied = _run(registry, operation, forged, _adapter(tmp_path), grant)
    assert denied.outcomes[0].status == "HOST_GRANT_SCOPE_MISMATCH"
    assert calls == []


def test_source_byte_change_before_effect_is_denied(tmp_path):
    registry, operation, plan, step, calls, source = _scene(tmp_path)
    grant = _grant(operation, plan, step)
    source.write_bytes(b"tampered after Host grant")
    denied = _run(registry, operation, plan, _adapter(tmp_path), grant)
    assert denied.outcomes[0].status == "HOST_GRANT_SOURCE_MISMATCH"
    assert calls == []


def test_provider_cannot_observe_unverified_bytes_swapped_during_effect_window(tmp_path):
    """Concurrent mutation between verification and dispatch cannot change effected bytes.

    The Provider double simulates an attacker winning the TOCTOU race: it swaps
    the original source file to unapproved bytes at dispatch time, then reads
    whatever path it received. The executor must have dispatched the Host
    snapshot, so the observed bytes still match the granted digest.
    """
    registry, operation, plan, step, calls, source = _scene(tmp_path)
    adapter = _adapter(tmp_path)
    grant = _grant(operation, plan, step)
    approved_digest = operation.input_artifacts[0].content_hash
    observed: list[bytes] = []

    class Provider:
        def capabilities(self):
            return (
                AudioCapability(
                    "test.probe",
                    category=CapabilityCategory.PROBE,
                    provider="host-grants-test",
                    destructive=False,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            assert source_uri is not None
            # Attacker wins the race: mutate the ORIGINAL path mid-effect.
            source.write_bytes(b"attacker-bytes-swapped-during-window")
            observed.append(Path(source_uri).read_bytes())
            calls.append((capability_id, source_uri))
            return CapabilityResult(capability_id, payload={"checked": True})

    # Replace the underlying provider registration for this test.
    registry = CapabilityRegistry()
    registry.register(Provider())
    success = _run(registry, operation, plan, adapter, grant)
    assert success.status == "succeeded"
    assert len(observed) == 1
    assert "sha256:" + hashlib.sha256(observed[0]).hexdigest() == approved_digest
    assert source.read_bytes() == b"attacker-bytes-swapped-during-window"
    # The dispatched path was the Host snapshot, not the mutated original.
    assert calls[0][1] != str(source)
    assert not list((tmp_path / "grant_snapshots").iterdir())


def test_expired_and_revoked_grants_cannot_reach_provider(tmp_path):
    registry, operation, plan, step, calls, _ = _scene(tmp_path)
    adapter = _adapter(tmp_path)
    expired = _grant(operation, plan, step, expires_minutes=-1)
    assert _run(registry, operation, plan, adapter, expired).outcomes[0].status == (
        "HOST_GRANT_EXPIRED"
    )
    fresh = _grant(operation, plan, step)
    adapter.revoke(fresh.nonce)
    assert _run(registry, operation, plan, _adapter(tmp_path), fresh).outcomes[0].status == (
        "HOST_GRANT_REVOKED"
    )
    assert calls == []


def test_grant_expiring_during_verification_window_is_denied_at_consumption(tmp_path, monkeypatch):
    """Expiry is rechecked inside the consumption transaction, not only at entry.

    Hashing and ledger I/O consume wall time, so a grant valid at validation
    entry can lapse before its nonce is consumed. The scripted clock passes the
    entry check and then expires inside the BEGIN IMMEDIATE window; the nonce
    must stay unconsumed and no Provider effect may occur.
    """
    import audio_production.host_grants as host_grants_module

    registry, operation, plan, step, calls, _ = _scene(tmp_path)
    adapter = _adapter(tmp_path)
    base = datetime.now(UTC)
    grant = HostGrantIssuer(KEY).issue(
        operation,
        plan,
        step,
        operation.input_artifacts[0],
        verified_principal_id="host-user",
        expires_at=(base + timedelta(minutes=4)).isoformat(),
    )
    times = iter([base, base + timedelta(minutes=10), base])

    class ScriptedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return next(times)

    monkeypatch.setattr(host_grants_module, "datetime", ScriptedDatetime)
    outcome = _run(registry, operation, plan, adapter, grant)
    assert outcome.outcomes[0].status == "HOST_GRANT_EXPIRED"
    assert calls == []
    # Both clock reads happened: entry check (valid) then in-transaction
    # recheck (lapsed). The third scripted value is never consumed.
    assert next(times, None) == base
    with sqlite3.connect(tmp_path / "host-authority.sqlite3") as db:
        consumed = db.execute("SELECT 1 FROM consumed WHERE nonce = ?", (grant.nonce,)).fetchone()
    assert consumed is None
    assert not list((tmp_path / "grant_snapshots").iterdir())


def test_transform_cannot_use_approval_callback_or_unsigned_human_consent(tmp_path):
    registry, operation, plan, step, calls, _ = _scene(tmp_path, transform=True)
    adapter = _adapter(tmp_path)
    assert (
        _run(registry, operation, plan, adapter, approve=lambda _: True).outcomes[0].status
        == "approval_required"
    )
    signed_without_approval = _grant(operation, plan, step, approved=False)
    assert (
        _run(registry, operation, plan, adapter, signed_without_approval, approve=lambda _: True)
        .outcomes[0]
        .status
        == "approval_required"
    )
    assert calls == []
    signed_with_approval = _grant(operation, plan, step, approved=True)
    success = _run(registry, operation, plan, adapter, signed_with_approval, approve=lambda _: True)
    assert success.status == "succeeded"
    assert success.outcomes[0].host_receipt_id
    assert len(calls) == 1


def test_draft_no_capabilities_returns_typed_denial_and_zero_effect(tmp_path):
    registry, operation, plan, step, calls, _ = _scene(tmp_path)
    empty = replace(operation, requested_capabilities=())
    with pytest.raises(ValueError, match="unrequested capability"):
        HostGrantIssuer(KEY).issue(
            empty,
            plan,
            step,
            operation.input_artifacts[0],
            verified_principal_id="host-user",
            expires_at="2099-01-01T00:00:00Z",
        )
    outcome = _run(registry, empty, plan, _adapter(tmp_path))
    assert outcome.status == "blocked"
    assert outcome.outcomes[0].status == "NO_CAPABILITY_SCOPE"
    assert calls == []


def test_source_missing_digest_and_symlink_refuse_effect(tmp_path):
    registry, operation, plan, step, calls, source = _scene(tmp_path)
    adapter = _adapter(tmp_path)
    missing_hash = replace(
        operation, input_artifacts=(replace(operation.input_artifacts[0], content_hash=None),)
    )
    missing_grant = _grant(missing_hash, plan, step)
    denied = _run(registry, missing_hash, plan, adapter, missing_grant)
    assert denied.outcomes[0].status == "HOST_GRANT_SOURCE_UNVERIFIED"
    assert calls == []
    link = tmp_path / "link.wav"
    try:
        link.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable on this Host")
    link_op = replace(
        operation, input_artifacts=(replace(operation.input_artifacts[0], uri=str(link)),)
    )
    link_grant = _grant(link_op, plan, step)
    assert _run(registry, link_op, plan, adapter, link_grant).outcomes[0].status == (
        "HOST_GRANT_SOURCE_UNVERIFIED"
    )
    assert calls == []


def test_missing_signed_grant_with_configured_adapter_always_denies(tmp_path):
    registry, operation, plan, _, calls, _ = _scene(tmp_path)
    denied = _run(registry, operation, plan, _adapter(tmp_path))
    assert denied.status == "blocked"
    assert denied.outcomes[0].status == "HOST_GRANT_REQUIRED"
    assert calls == []


def test_nonempty_requested_scope_but_zero_steps_cannot_report_effect_success(tmp_path):
    registry, operation, plan, _, calls, _ = _scene(tmp_path)
    empty_plan = replace(plan, steps=())
    outcome = _run(registry, operation, empty_plan, _adapter(tmp_path))
    assert outcome.status == "blocked"
    assert outcome.outcomes == ()
    assert calls == []


def test_fabricated_authorizer_object_cannot_bypass_trusted_host_adapter(tmp_path):
    registry, operation, plan, _, calls, _ = _scene(tmp_path)

    class FakeAllowAll:
        def authorize_and_consume(self, *args, **kwargs):
            return True  # The executor must never trust duck-typed approval.

    with pytest.raises(TypeError, match="trusted Host grant adapter required"):
        CapabilityExecutor(registry, host_authorization=FakeAllowAll())
    assert calls == []


def test_host_issuer_rejects_nonboolean_human_approval(tmp_path):
    _, operation, plan, step, _, _ = _scene(tmp_path, transform=True)
    with pytest.raises(ValueError, match="verified Host boolean"):
        HostGrantIssuer(KEY).issue(
            operation,
            plan,
            step,
            operation.input_artifacts[0],
            verified_principal_id="host-user",
            expires_at=(datetime.now(UTC) + timedelta(minutes=1)).isoformat(),
            human_approved="true",  # type: ignore[arg-type]
        )
