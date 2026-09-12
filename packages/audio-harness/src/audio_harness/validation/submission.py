"""Submission validation and idempotency (P0-07).

The SERVER is the final validator: whatever a UI checked, a submission is only
accepted if it satisfies every field's ``value_schema`` here. Pipeline::

    guards (size/depth/text)   -> GuardViolation        (infra-level rejection)
    structural checks          -> aggregated Issues
    per-field schema checks    -> aggregated Issues
    any issue                  -> SubmissionRejected(every issue)

Idempotency is a first-class concern: each submission carries a
client-supplied ``submission_id`` (the idempotency key). The
``IdempotencyStore`` is an explicit Port -- the in-memory adapter below is for
dev/tests; the durable store arrives with P0-03/P0-09 behind the same
protocol (Use Case -> Port -> UoW -> Scoped Repository; no
``service.repository.*``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Protocol

from ..contracts import (
    ContractValidationError,
    FormSpec,
    FormWidget,
    assert_canonical_data,
    canonical_json_bytes,
    content_hash,
)
from ..contracts.canonical import to_plain
from .errors import IdempotencyConflict, Issue, SubmissionRejected
from .formspec_validator import DISPLAY_WIDGETS
from .guards import DEFAULT_LIMITS, GuardLimits, scan_payload
from .json_schema import validate_value

__all__ = [
    "FormSubmission",
    "IdempotencyStore",
    "InMemoryIdempotencyStore",
    "SubmissionReceipt",
    "submit_form",
    "validate_submission",
]

#: Widgets whose array value is a SET of choices: entries must not repeat.
_UNIQUENESS_WIDGETS = frozenset({FormWidget.MULTI_SELECT, FormWidget.TAG_PICKER})


@dataclass(frozen=True)
class FormSubmission:
    """One user answer set. ``submission_id`` is the client idempotency key."""

    submission_id: str
    formspec_id: str
    values: Mapping[str, object]
    submitted_by: str = ""

    def __post_init__(self) -> None:
        for what in ("submission_id", "formspec_id"):
            value = getattr(self, what)
            if not isinstance(value, str) or not value.strip():
                raise ContractValidationError(f"{what} must be a non-empty string")
        if not isinstance(self.values, Mapping):
            raise ContractValidationError("values must be a mapping")
        assert_canonical_data(self.values, "values")


@dataclass(frozen=True)
class SubmissionReceipt:
    """The durable result of one submission (what P0-03 will persist)."""

    submission_id: str
    formspec_id: str
    request_hash: str
    accepted: bool = True
    replayed: bool = False
    normalized_values: Mapping[str, object] = field(default_factory=dict)


class IdempotencyStore(Protocol):
    """Port for the durable idempotency record store (P0-03/P0-09)."""

    def get(self, submission_id: str) -> SubmissionReceipt | None: ...

    def put(self, receipt: SubmissionReceipt) -> None: ...


class InMemoryIdempotencyStore:
    """Simple dict-backed adapter (dev/tests). NOT durable."""

    def __init__(self) -> None:
        self._receipts: dict[str, SubmissionReceipt] = {}

    def get(self, submission_id: str) -> SubmissionReceipt | None:
        return self._receipts.get(submission_id)

    def put(self, receipt: SubmissionReceipt) -> None:
        self._receipts[receipt.submission_id] = receipt

    def __len__(self) -> int:
        return len(self._receipts)


def _structural_issues(spec: FormSpec, submission: FormSubmission) -> list[Issue]:
    issues: list[Issue] = []
    if submission.formspec_id != spec.formspec_id:
        issues.append(
            Issue(
                "$.formspec_id",
                f"submission targets {submission.formspec_id!r} "
                f"but the form is {spec.formspec_id!r}",
            )
        )
    fields = {form_field.field_id: form_field for form_field in spec.fields}
    for field_id, value in submission.values.items():
        target = fields.get(field_id)
        if target is None:
            issues.append(Issue(f"$.{field_id}", "unknown field"))
        elif target.widget in DISPLAY_WIDGETS:
            issues.append(Issue(f"$.{field_id}", "display-only widget does not take a value"))
        elif value is None:
            issues.append(Issue(f"$.{field_id}", "null is not a form value; omit the field"))
    for form_field in spec.fields:
        if form_field.required and form_field.field_id not in submission.values:
            issues.append(Issue(f"$.{form_field.field_id}", "required value missing"))
    return issues


def validate_submission(
    spec: FormSpec,
    submission: FormSubmission,
    *,
    limits: GuardLimits = DEFAULT_LIMITS,
) -> dict[str, object]:
    """Server-authoritative validation; returns normalized plain-JSON values.

    Raises ``GuardViolation`` for oversize/dirty payloads and
    ``SubmissionRejected`` (carrying EVERY issue) for anything invalid.
    """
    scan_payload(
        dict(submission.values), what=f"submission {submission.submission_id}", limits=limits
    )
    issues = _structural_issues(spec, submission)
    fields = {form_field.field_id: form_field for form_field in spec.fields}
    for field_id, value in submission.values.items():
        target = fields.get(field_id)
        if target is None or value is None:
            continue  # already reported structurally
        issues.extend(
            validate_value(value, target.value_schema, path=f"$.{field_id}", limits=limits)
        )
        if (
            target.widget in _UNIQUENESS_WIDGETS
            and isinstance(value, list)
            and len({canonical_json_bytes(entry) for entry in value}) != len(value)
        ):
            issues.append(Issue(f"$.{field_id}", "duplicate entries"))
    if issues:
        raise SubmissionRejected(issues)
    normalized = to_plain(dict(submission.values))
    assert isinstance(normalized, dict)
    return normalized


def submit_form(
    store: IdempotencyStore,
    spec: FormSpec,
    submission: FormSubmission,
    *,
    limits: GuardLimits = DEFAULT_LIMITS,
) -> SubmissionReceipt:
    """Validate + record a submission with idempotency awareness.

    Same key + same payload -> replay of the stored receipt (``replayed=True``).
    Same key + new payload  -> ``IdempotencyConflict`` (never silently
    overwrites). Invalid payload -> ``SubmissionRejected`` and NOTHING is
    stored, so the client may correct the values and retry with the SAME
    idempotency key.
    """
    request_hash = content_hash(
        {"formspec_id": submission.formspec_id, "values": submission.values}
    )
    prior = store.get(submission.submission_id)
    if prior is not None:
        if prior.request_hash == request_hash:
            return replace(prior, replayed=True)
        raise IdempotencyConflict(
            f"submission_id {submission.submission_id!r} was already used with a different payload"
        )
    normalized = validate_submission(spec, submission, limits=limits)
    receipt = SubmissionReceipt(
        submission_id=submission.submission_id,
        formspec_id=submission.formspec_id,
        request_hash=request_hash,
        accepted=True,
        normalized_values=normalized,
    )
    store.put(receipt)
    return receipt
