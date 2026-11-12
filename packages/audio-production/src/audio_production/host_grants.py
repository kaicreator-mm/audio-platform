"""SC05 Host-issued, single-use capability grants.

This module is the *verifier* boundary, not a user-facing permission issuer.
HostGrantIssuer must run only in the trusted Host authorization service after
it has verified principal identity and explicit human consent where required.
Never put its signing secret in an AI planner, HTTP handler, model prompt or
untrusted audio operation. The SQLite ledger must have Host-controlled ACLs.
A successful verification is NOT evidence that a provider effected an OS change.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from .contracts import ActionPlan, ActionStep, AudioArtifactRef, AudioOperation


def _digest(value: object) -> str:
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def plan_digest(plan: ActionPlan) -> str:
    """Bind all ordered steps, parameters and risk/approval metadata, not only plan_id."""
    return _digest(
        {
            "plan_id": plan.plan_id,
            "operation_id": plan.operation_id,
            "planner": plan.planner,
            "ai_runtime_operation_id": plan.ai_runtime_operation_id,
            "steps": [
                {
                    "step_id": s.step_id,
                    "capability_id": s.capability_id,
                    "source_artifact_id": s.source_artifact_id,
                    "parameters": dict(s.parameters),
                    "risk": str(s.risk),
                    "requires_approval": s.requires_approval,
                    "output_role": s.output_role,
                }
                for s in plan.steps
            ],
        }
    )


def _grant_expired(grant: SignedHostGrant, now: datetime) -> bool:
    expires = datetime.fromisoformat(grant.expires_at.replace("Z", "+00:00"))
    return expires.tzinfo is None or expires <= now


@dataclass(frozen=True, slots=True)
class SignedHostGrant:
    principal_id: str
    operation_id: str
    plan_hash: str
    step_id: str
    capability_id: str
    source_artifact_id: str
    source_uri: str
    source_revision: str
    harness_revision: str
    parameters_hash: str
    expires_at: str
    nonce: str
    human_approved: bool
    signature: str

    def claims(self) -> dict[str, object]:
        values = asdict(self)
        del values["signature"]
        return values


@dataclass(frozen=True, slots=True)
class HostGrantDecision:
    allowed: bool
    code: str
    receipt_id: str | None = None
    principal_id: str | None = None
    # Host-verified byte snapshot the Provider must read for its effect; the
    # mutable caller-supplied source path is never handed to a Provider.
    effect_source_uri: str | None = None


class HostAuthorizationPort(Protocol):
    def authorize_and_consume(
        self,
        grant: SignedHostGrant,
        operation: AudioOperation,
        plan: ActionPlan,
        step: ActionStep,
        artifact: AudioArtifactRef,
        *,
        human_approval_required: bool,
    ) -> HostGrantDecision: ...


class HostGrantIssuer:
    """Trusted Host-side issuer ONLY. Not a shortcut for caller-supplied approval."""

    def __init__(self, host_signing_key: bytes) -> None:
        if len(host_signing_key) < 32:
            raise ValueError("Host signing key must contain at least 32 bytes")
        self._key = host_signing_key

    def issue(
        self,
        operation: AudioOperation,
        plan: ActionPlan,
        step: ActionStep,
        artifact: AudioArtifactRef,
        *,
        verified_principal_id: str,
        expires_at: str,
        human_approved: bool = False,
        nonce: str | None = None,
    ) -> SignedHostGrant:
        if not verified_principal_id:
            raise ValueError("Host must identify a verified principal")
        if not isinstance(human_approved, bool):
            raise ValueError("human_approved must be a verified Host boolean")
        if plan.operation_id != operation.operation_id:
            raise ValueError("plan does not belong to operation")
        if step not in plan.steps or artifact.artifact_id != step.source_artifact_id:
            raise ValueError("step or artifact does not belong to authorized plan")
        if step.capability_id not in operation.requested_capabilities:
            raise ValueError("cannot issue unrequested capability")
        value = nonce or secrets.token_hex(16)
        if len(value) < 16:
            raise ValueError("nonce must be at least 16 characters")
        claims = {
            "principal_id": verified_principal_id,
            "operation_id": operation.operation_id,
            "plan_hash": plan_digest(plan),
            "step_id": step.step_id,
            "capability_id": step.capability_id,
            "source_artifact_id": artifact.artifact_id,
            "source_uri": artifact.uri,
            "source_revision": artifact.content_hash or "",
            "harness_revision": operation.harness_snapshot_id,
            "parameters_hash": _digest(dict(step.parameters)),
            "expires_at": expires_at,
            "nonce": value,
            "human_approved": human_approved,
        }
        signature = hmac.new(self._key, _digest(claims).encode("ascii"), hashlib.sha256).hexdigest()
        return SignedHostGrant(
            principal_id=verified_principal_id,
            operation_id=operation.operation_id,
            plan_hash=plan_digest(plan),
            step_id=step.step_id,
            capability_id=step.capability_id,
            source_artifact_id=artifact.artifact_id,
            source_uri=artifact.uri,
            source_revision=artifact.content_hash or "",
            harness_revision=operation.harness_snapshot_id,
            parameters_hash=_digest(dict(step.parameters)),
            expires_at=expires_at,
            nonce=value,
            human_approved=human_approved,
            signature=signature,
        )


class SqliteHostGrantAdapter:
    """Host-owned durable nonce/revocation ledger + signed grant and local byte check.

    Trusted Host composition supplies the secret, identity and a protected DB path.
    No boolean callback, static registry membership or test double can mint authority.
    One nonce is consumed BEFORE Provider dispatch (a failure also consumes it).
    Verified source bytes are snapshotted into the Host-controlled store and the
    decision carries only that snapshot path as the Provider effect source, so a
    concurrent mutation of the caller's path can never change effected bytes.
    """

    def __init__(self, host_signing_key: bytes, ledger_path: Path, principal_id: str) -> None:
        if len(host_signing_key) < 32 or not principal_id:
            raise ValueError("missing trusted Host signing key or principal")
        self._key = host_signing_key
        self._path = Path(ledger_path)
        self._principal = principal_id
        # A caller must supply an existing Host-provisioned directory. The
        # verifier never creates arbitrary directory trees or grants OS ACLs;
        # it only provisions one deterministic snapshot subdirectory inside it.
        if not self._path.parent.is_dir():
            raise ValueError("Host grant ledger parent directory is not provisioned")
        self._snapshots = self._path.parent / "grant_snapshots"
        self._snapshots.mkdir(exist_ok=True)
        with sqlite3.connect(self._path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS consumed ("
                "nonce TEXT PRIMARY KEY, receipt_id TEXT NOT NULL, consumed_at TEXT NOT NULL)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS revoked (nonce TEXT PRIMARY KEY)")

    def revoke(self, nonce: str) -> None:
        """Host-only administrative revocation; revoking never grants authority."""
        with sqlite3.connect(self._path, timeout=5) as db:
            db.execute("INSERT OR IGNORE INTO revoked(nonce) VALUES (?)", (nonce,))

    def authorize_and_consume(
        self,
        grant: SignedHostGrant,
        operation: AudioOperation,
        plan: ActionPlan,
        step: ActionStep,
        artifact: AudioArtifactRef,
        *,
        human_approval_required: bool,
    ) -> HostGrantDecision:
        snapshot_path: Path | None = None

        def deny(code: str) -> HostGrantDecision:
            # Any denial after snapshot creation must not leave Host-store
            # bytes behind that no live grant will ever consume again.
            if snapshot_path is not None:
                try:
                    snapshot_path.unlink(missing_ok=True)
                except OSError:
                    pass
            return HostGrantDecision(False, code)

        if not isinstance(grant, SignedHostGrant):
            return deny("HOST_GRANT_INVALID")
        if not isinstance(grant.human_approved, bool):
            return deny("HOST_GRANT_INVALID")
        if not grant.principal_id or grant.principal_id != self._principal:
            return deny("HOST_GRANT_PRINCIPAL_MISMATCH")
        try:
            expected = hmac.new(
                self._key, _digest(grant.claims()).encode("ascii"), hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(expected, grant.signature):
                return deny("HOST_GRANT_INVALID")
            now = datetime.now(UTC)
            if _grant_expired(grant, now):
                return deny("HOST_GRANT_EXPIRED")
            # SC05 grants are short-lived, never evergreen capability rights.
            expires = datetime.fromisoformat(grant.expires_at.replace("Z", "+00:00"))
            if expires > now + timedelta(minutes=5):
                return deny("HOST_GRANT_EXPIRY_TOO_LONG")
            if human_approval_required and not grant.human_approved:
                return deny("approval_required")
            if not grant.nonce or len(grant.nonce) < 16:
                return deny("HOST_GRANT_INVALID")
            if (
                grant.operation_id != operation.operation_id
                or grant.plan_hash != plan_digest(plan)
                or grant.step_id != step.step_id
                or grant.capability_id != step.capability_id
                or grant.source_artifact_id != artifact.artifact_id
                or grant.source_uri != artifact.uri
                or grant.source_revision != (artifact.content_hash or "")
                or grant.harness_revision != operation.harness_snapshot_id
                or grant.parameters_hash != _digest(dict(step.parameters))
            ):
                return deny("HOST_GRANT_SCOPE_MISMATCH")
            # A source path/URI cannot be validated from a caller-provided hash alone.
            # For now, admit only existing, non-symlink local file paths.
            # A trusted Host URI resolver is required for non-local assets.
            if not artifact.content_hash or not artifact.content_hash.startswith("sha256:"):
                return deny("HOST_GRANT_SOURCE_UNVERIFIED")
            path = Path(artifact.uri)
            if not path.is_file() or path.is_symlink():
                return deny("HOST_GRANT_SOURCE_UNVERIFIED")
            receipt_id = _digest(
                {
                    "principal": grant.principal_id,
                    "nonce": grant.nonce,
                    "operation": operation.operation_id,
                    "plan": grant.plan_hash,
                    "step": step.step_id,
                    "source": artifact.content_hash,
                }
            )
            # Hash and snapshot the source bytes in a single pass so the
            # Provider can only ever read bytes whose digest matched the
            # grant, even if the original path is mutated between
            # verification and dispatch. The snapshot lives only in the
            # Host-provisioned store; the mutable caller path is never
            # handed to a Provider (TOCTOU binding).
            snapshot_path = self._snapshots / f"snap-{receipt_id[:16]}.bin"
            actual = hashlib.sha256()
            try:
                with path.open("rb") as stream, snapshot_path.open("wb") as snapshot:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        actual.update(block)
                        snapshot.write(block)
            except OSError:
                snapshot_path.unlink(missing_ok=True)
                return deny("HOST_GRANT_SOURCE_UNVERIFIED")
            if not hmac.compare_digest(artifact.content_hash, "sha256:" + actual.hexdigest()):
                snapshot_path.unlink(missing_ok=True)
                return deny("HOST_GRANT_SOURCE_MISMATCH")
            # BEGIN IMMEDIATE serializes competing consumers (including processes).
            # A one-shot nonce is never restored after a failed effect.
            with sqlite3.connect(self._path, timeout=5, isolation_level=None) as db:
                db.execute("BEGIN IMMEDIATE")
                try:
                    if db.execute(
                        "SELECT 1 FROM revoked WHERE nonce = ?", (grant.nonce,)
                    ).fetchone():
                        db.execute("ROLLBACK")
                        return deny("HOST_GRANT_REVOKED")
                    # Source hashing and ledger I/O take wall time; a grant that
                    # expired inside that window must not be consumed or effected.
                    if _grant_expired(grant, datetime.now(UTC)):
                        db.execute("ROLLBACK")
                        return deny("HOST_GRANT_EXPIRED")
                    db.execute(
                        "INSERT INTO consumed VALUES (?, ?, ?)",
                        (grant.nonce, receipt_id, datetime.now(UTC).isoformat()),
                    )
                    db.execute("COMMIT")
                except sqlite3.IntegrityError:
                    db.execute("ROLLBACK")
                    return deny("HOST_GRANT_REPLAYED")
                except Exception:
                    db.execute("ROLLBACK")
                    if snapshot_path is not None:
                        try:
                            snapshot_path.unlink(missing_ok=True)
                        except OSError:
                            pass
                    raise
            return HostGrantDecision(
                True, "HOST_GRANT_CONSUMED", receipt_id, self._principal, str(snapshot_path)
            )
        except (OSError, ValueError, TypeError, sqlite3.Error):
            # Corrupt ledgers, missing files, malformed tokens fail closed.
            return deny("HOST_GRANT_INVALID")


__all__ = [
    "HostAuthorizationPort",
    "HostGrantDecision",
    "HostGrantIssuer",
    "SignedHostGrant",
    "SqliteHostGrantAdapter",
    "plan_digest",
]
