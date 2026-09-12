"""Frozen contract records: registry identity, primitives and snapshots.

Authoring/runtime separation (ADR-003 hard invariant, PRD section 10):

* ``HarnessPrimitive`` carries authoring state (``notes``, ``review``,
  ``confidence``). Those fields are declared in AUTHORING_ONLY_FIELDS: they
  never travel in the canonical contract payload, never appear in the JSON
  Schema and never change a content hash. Registry/persistence layers (P0-03)
  own them.
* ``ResolvedPrimitive`` / ``HarnessSnapshot`` carry only resolved, hashable
  runtime facts; they have no authoring fields at all.

Identity: ``HarnessVersion.version_id`` is derived ("package@semver") and
immutable; ``HarnessSnapshot`` carries a content hash over its own canonical
payload so tampering is detectable (``verify_integrity``).
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace

from .canonical import content_hash
from .common import (
    AUTHORING_ONLY_FIELDS,
    SEMVER_RE,
    _identifier,
    _non_empty,
    _timestamp,
    _tokens,
)
from .errors import ContractValidationError, LifecycleViolation
from .rules_ast import Rule
from .vocabularies import (
    ALLOWED_LIFECYCLE_TRANSITIONS,
    EXECUTABLE_AUTHORITIES,
    KIND_ALLOWED_AUTHORITIES,
    RULE_BEARING_KINDS,
    AliasKind,
    Authority,
    ExecutionMode,
    LifecycleStatus,
    PrimitiveKind,
    ReviewDecision,
    RiskLevel,
    SourceKind,
    coerce_enum,
)


@dataclass(frozen=True)
class Applicability:
    """Deterministic applicability metadata (PRD section 10; L2 stage-1 filter).

    P0-04's progressive resolver filters on exactly these facets BEFORE any AI
    selection is allowed. All facets are optional; an empty Applicability means
    "applicable within its package, no additional filter".
    """

    task_kinds: tuple[str, ...] = ()
    scopes: tuple[str, ...] = ()
    asset_types: tuple[str, ...] = ()
    required_capabilities: tuple[str, ...] = ()
    preconditions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for f in fields(self):
            _tokens(getattr(self, f.name), f"applicability.{f.name}")


@dataclass(frozen=True)
class SourceRef:
    """One provenance pointer. External knowledge never bypasses provenance
    (PRD S6): the ref string identifies the Cairn assertion / document."""

    ref: str
    kind: SourceKind

    def __post_init__(self) -> None:
        _non_empty(self.ref, "source ref")
        object.__setattr__(self, "kind", coerce_enum(SourceKind, self.kind, "source kind"))


@dataclass(frozen=True)
class ReviewMetadata:
    """Authoring-side review record (never part of a contract payload)."""

    reviewer: str
    decision: ReviewDecision
    reviewed_at: str

    def __post_init__(self) -> None:
        _non_empty(self.reviewer, "review.reviewer")
        object.__setattr__(
            self,
            "decision",
            coerce_enum(ReviewDecision, self.decision, "review decision"),
        )
        _timestamp(self.reviewed_at, "review.reviewed_at")


@dataclass(frozen=True)
class HarnessPackage:
    """A named bundle of primitives with acyclic dependencies (PRD section 28).

    Cycle detection ACROSS packages is the compiler's job (P0-04); the record
    itself only rejects a self-dependency and malformed ids.
    """

    package_id: str
    display_name: str
    description: str
    depends_on: tuple[str, ...]
    created_at: str
    updated_at: str

    def __post_init__(self) -> None:
        _identifier(self.package_id, "package_id")
        _non_empty(self.display_name, "display_name")
        _non_empty(self.description, "description")
        deps = _tokens(self.depends_on, "depends_on")
        if self.package_id in deps:
            raise ContractValidationError(f"package {self.package_id} cannot depend on itself")
        _timestamp(self.created_at, "created_at")
        _timestamp(self.updated_at, "updated_at")


@dataclass(frozen=True)
class HarnessVersion:
    """An immutable release of a package (PRD sections 11-12).

    ``version_id`` ("package@semver") is derived and therefore immutable; the
    status may only move along ALLOWED_LIFECYCLE_TRANSITIONS via ``transition``,
    which returns a NEW record and leaves the original untouched.
    """

    package_id: str
    version: str
    status: LifecycleStatus
    execution_mode: ExecutionMode
    risk_level: RiskLevel
    primitive_ids: tuple[str, ...]
    created_at: str
    created_by: str
    updated_at: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.package_id, "package_id")
        if not isinstance(self.version, str) or not SEMVER_RE.match(self.version):
            raise ContractValidationError(
                f"version must be semver (MAJOR.MINOR.PATCH), got {self.version!r}"
            )
        object.__setattr__(
            self, "status", coerce_enum(LifecycleStatus, self.status, "lifecycle status")
        )
        object.__setattr__(
            self,
            "execution_mode",
            coerce_enum(ExecutionMode, self.execution_mode, "execution mode"),
        )
        object.__setattr__(
            self, "risk_level", coerce_enum(RiskLevel, self.risk_level, "risk level")
        )
        if not isinstance(self.primitive_ids, (tuple, list)) or not self.primitive_ids:
            raise ContractValidationError(
                "primitive_ids must be a non-empty sequence of primitive ids"
            )
        _tokens(self.primitive_ids, "primitive_ids")
        _timestamp(self.created_at, "created_at")
        _non_empty(self.created_by, "created_by")
        if self.updated_at is not None:
            _timestamp(self.updated_at, "updated_at")

    @property
    def version_id(self) -> str:
        return f"{self.package_id}@{self.version}"

    def transition(self, to: LifecycleStatus, at: str) -> HarnessVersion:
        """Return a NEW version record moved along the frozen state machine.

        Illegal jumps raise :class:`LifecycleViolation`; the original record is
        never mutated, and identity (``version_id``) never changes.
        """
        target = coerce_enum(LifecycleStatus, to, "lifecycle status")
        allowed = ALLOWED_LIFECYCLE_TRANSITIONS[self.status]
        if target not in allowed:
            raise LifecycleViolation(
                f"illegal lifecycle transition {self.status.value} -> "
                f"{target.value} for {self.version_id}"
            )
        return replace(self, status=target, updated_at=at)


@dataclass(frozen=True)
class HarnessAlias:
    """A mutable pointer from (package, alias kind) to a concrete version.

    Moving an alias NEVER affects operations that already pinned a version or
    snapshot (ADR-005); those hold version_id/snapshot_id by value.
    """

    package_id: str
    alias: AliasKind
    version_id: str
    updated_at: str
    updated_by: str

    def __post_init__(self) -> None:
        _identifier(self.package_id, "package_id")
        object.__setattr__(self, "alias", coerce_enum(AliasKind, self.alias, "alias kind"))
        if not isinstance(self.version_id, str) or not self.version_id.startswith(
            f"{self.package_id}@"
        ):
            raise ContractValidationError(
                f"alias version_id {self.version_id!r} must be "
                f"{self.package_id}@<version> (aliases cannot cross packages)"
            )
        _timestamp(self.updated_at, "updated_at")
        _non_empty(self.updated_by, "updated_by")


@dataclass(frozen=True)
class HarnessPrimitive:
    """The authoring-time contract record (PRD section 10).

    Authority/kind interlock:

    * authority must be in KIND_ALLOWED_AUTHORITIES[kind];
    * HARD authority (Standard/Constraint) requires at least one bound rule id;
    * only RULE_BEARING_KINDS (Standard/Constraint/Technique) may bind rules at
      all -- a Pattern can never carry enforceable rules.
    """

    primitive_id: str
    kind: PrimitiveKind
    name: str
    authority: Authority
    risk_level: RiskLevel
    status: LifecycleStatus
    goal: str
    created_at: str
    updated_at: str
    description: str = ""
    applicability: Applicability | None = None
    provenance_refs: tuple[SourceRef, ...] = ()
    rule_ids: tuple[str, ...] = ()
    notes: str = ""
    review: ReviewMetadata | None = None
    confidence: float | None = None

    def __post_init__(self) -> None:
        _identifier(self.primitive_id, "primitive_id")
        object.__setattr__(self, "kind", coerce_enum(PrimitiveKind, self.kind, "primitive kind"))
        _non_empty(self.name, "name")
        object.__setattr__(self, "authority", coerce_enum(Authority, self.authority, "authority"))
        object.__setattr__(
            self, "risk_level", coerce_enum(RiskLevel, self.risk_level, "risk level")
        )
        object.__setattr__(
            self, "status", coerce_enum(LifecycleStatus, self.status, "lifecycle status")
        )
        _non_empty(self.goal, "goal")
        _timestamp(self.created_at, "created_at")
        _timestamp(self.updated_at, "updated_at")
        if self.authority not in KIND_ALLOWED_AUTHORITIES[self.kind]:
            allowed = sorted(a.value for a in KIND_ALLOWED_AUTHORITIES[self.kind])
            raise ContractValidationError(
                f"authority {self.authority.value!r} is not allowed for kind "
                f"{self.kind.value!r} (allowed: {allowed})"
            )
        rule_ids = _tokens(self.rule_ids, "rule_ids")
        object.__setattr__(self, "rule_ids", rule_ids)
        if self.kind not in RULE_BEARING_KINDS and rule_ids:
            bearing = sorted(k.value for k in RULE_BEARING_KINDS)
            raise ContractValidationError(
                f"kind {self.kind.value!r} cannot bind rules; only {bearing} "
                "may reference rule ids (soft knowledge never becomes a Rule)"
            )
        if self.authority is Authority.HARD and not rule_ids:
            raise ContractValidationError(
                f"primitive {self.primitive_id}: hard authority requires at least "
                "one bound rule id (a hard fact must be mechanically checkable)"
            )
        if self.applicability is not None and not isinstance(self.applicability, Applicability):
            raise ContractValidationError("applicability must be an Applicability record")
        for ref in self.provenance_refs:
            if not isinstance(ref, SourceRef):
                raise ContractValidationError("provenance_refs must contain SourceRef")
        if self.confidence is not None and not (
            isinstance(self.confidence, (int, float))
            and not isinstance(self.confidence, bool)
            and 0.0 <= float(self.confidence) <= 1.0
        ):
            raise ContractValidationError(
                f"confidence must be null or a number in [0, 1], got {self.confidence!r}"
            )


@dataclass(frozen=True)
class ResolvedPrimitive:
    """The runtime primitive inside a snapshot: authoring state resolved away
    (no notes/review/confidence/status -- PRD section 10 runtime side)."""

    primitive_id: str
    kind: PrimitiveKind
    name: str
    authority: Authority
    risk_level: RiskLevel
    goal: str
    description: str = ""
    applicability: Applicability | None = None
    provenance_refs: tuple[SourceRef, ...] = ()
    rule_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.primitive_id, "primitive_id")
        object.__setattr__(self, "kind", coerce_enum(PrimitiveKind, self.kind, "primitive kind"))
        _non_empty(self.name, "name")
        object.__setattr__(self, "authority", coerce_enum(Authority, self.authority, "authority"))
        object.__setattr__(
            self, "risk_level", coerce_enum(RiskLevel, self.risk_level, "risk level")
        )
        _non_empty(self.goal, "goal")
        if self.applicability is not None and not isinstance(self.applicability, Applicability):
            raise ContractValidationError("applicability must be an Applicability record")
        for ref in self.provenance_refs:
            if not isinstance(ref, SourceRef):
                raise ContractValidationError("provenance_refs must contain SourceRef")
        _tokens(self.rule_ids, "rule_ids")
        if self.authority not in KIND_ALLOWED_AUTHORITIES[self.kind]:
            raise ContractValidationError(
                f"authority {self.authority.value!r} is not allowed for kind {self.kind.value!r}"
            )
        if self.authority in EXECUTABLE_AUTHORITIES and not self.rule_ids:
            raise ContractValidationError(
                f"resolved primitive {self.primitive_id}: executable authority "
                "requires bound rule ids"
            )


@dataclass(frozen=True)
class HarnessSnapshot:
    """An immutable, content-hashed compilation of one package version
    (PRD section 12; L2 compiler contract). ``content_hash`` covers the entire
    canonical payload except the hash itself, so ``verify_integrity`` detects
    any mutation of a snapshot that claims an identity."""

    snapshot_id: str
    package_id: str
    version_id: str
    compiler_version: str
    compiled_at: str
    primitives: tuple[ResolvedPrimitive, ...]
    rules: tuple[Rule, ...]
    required_tools: tuple[str, ...]
    provenance_refs: tuple[SourceRef, ...] = ()
    content_hash: str | None = None

    def __post_init__(self) -> None:
        from .payload import to_payload

        _identifier(self.snapshot_id, "snapshot_id")
        _identifier(self.package_id, "package_id")
        if not isinstance(self.version_id, str) or not self.version_id.startswith(
            f"{self.package_id}@"
        ):
            raise ContractValidationError(
                f"snapshot version_id {self.version_id!r} must pin a version of {self.package_id}"
            )
        _non_empty(self.compiler_version, "compiler_version")
        _timestamp(self.compiled_at, "compiled_at")
        seen: set[str] = set()
        for p in self.primitives:
            if not isinstance(p, ResolvedPrimitive):
                raise ContractValidationError("primitives must be ResolvedPrimitive")
            if p.primitive_id in seen:
                raise ContractValidationError(f"duplicate resolved primitive {p.primitive_id}")
            seen.add(p.primitive_id)
        rule_ids: set[str] = set()
        for r in self.rules:
            if not isinstance(r, Rule):
                raise ContractValidationError("rules must be Rule records")
            if r.rule_id in rule_ids:
                raise ContractValidationError(f"duplicate rule {r.rule_id}")
            rule_ids.add(r.rule_id)
        _tokens(self.required_tools, "required_tools")
        for ref in self.provenance_refs:
            if not isinstance(ref, SourceRef):
                raise ContractValidationError("provenance_refs must contain SourceRef")
        if self.content_hash is None:
            payload = to_payload(self)
            computed = content_hash({k: v for k, v in payload.items() if k != "content_hash"})
            object.__setattr__(self, "content_hash", computed)

    def verify_integrity(self) -> bool:
        """True iff the stored content hash still matches the content."""
        from .payload import to_payload

        if self.content_hash is None:
            return False
        payload = to_payload(self)
        recomputed = content_hash({k: v for k, v in payload.items() if k != "content_hash"})
        return recomputed == self.content_hash


def contract_fields(record_type: type) -> tuple:
    """Dataclass fields minus authoring-only fields (the contract surface)."""
    return tuple(f for f in fields(record_type) if f.name not in AUTHORING_ONLY_FIELDS)
