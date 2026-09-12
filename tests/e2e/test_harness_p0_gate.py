"""P0-15: local end-to-end integration chains over the real ops-api app.

Every chain is fully local (SQLite profile + FastAPI TestClient + direct
worker-handler call -- the repository's legal E2E form). Together they cover
the P0 release gates that need a full stack rather than a unit:

* Source Inspection: seed assembly -> SQLite registry (via the application's
  bound unit of work) -> API resolve into an immutable pin -> form
  plan/submit (planner happy path, deterministic fallback on hostile planner
  output, server-authoritative submission + idempotency) -> P0-06 rule
  evaluation over the rules the PINNED SNAPSHOT delivered over the wire ->
  ``OperationEvidence`` bound to the pinned snapshot id.
* Delivery QC: the same chain parameterized by delivery profiles -- the SAME
  input diverges across two profiles exactly on the loudness target, and an
  unresolvable profile fails every profile rule closed (never a pass).
* AI Runtime fake path: one ``HarnessOperationRequest`` through
  ``AIExecutionPort`` + the deterministic fake adapter, asserting the port
  contract, trace/operation id propagation (success, timeout and
  invalid-output) and ``OperationEvidence.ai_runtime_operation_id``.
* Snapshot pinning: after a guarded alias promotion, an operation that already
  pinned still verifies against -- and evaluates under -- its ORIGINAL
  snapshot, while a fresh resolve pins the new one.
* Replay: one durable ``harness.replay`` job through the real worker handler
  (claim -> replay -> report on disk -> finish), with a decision-level diff
  that is exactly the seeded rule change.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest
from adapters.ai_runtime.fake import (
    FakeAIExecution,
    FakeAIRuntimeInvalidOutputError,
    FakeAIRuntimeTimeoutError,
)
from audio_harness import ai_runtime, rules_eval
from audio_harness import contracts as hc
from audio_harness import replay as hreplay
from audio_harness.aliasing import HarnessPin, verify_pinned_snapshot
from audio_harness.seeds import delivery_qc as dq
from audio_harness.seeds import source_inspection as si
from audio_harness.validation import (
    FormPlannerRequest,
    FormSubmission,
    InMemoryIdempotencyStore,
    PlannerResponse,
    SubmissionRejected,
    plan_or_fallback,
    submit_form,
)
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from audio_platform_worker.harness_replay import run_harness_replay
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "t" * 32
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
UTC = "2026-09-12T10:00:00+00:00"
LATER = "2026-09-12T11:00:00+00:00"
SI_PKG = si.SEED_PACKAGE_ID
DQ_PKG = dq.SEED_PACKAGE_ID
REPLAY_CASES = ROOT / "eval" / "harness" / "cases" / "audio-source-inspection-seed.json"

OUTCOME = rules_eval.RuleEvaluationOutcome


# ----------------------------------------------------------------- fixtures


@pytest.fixture
def app(tmp_path: Path) -> tuple[TestClient, Any]:
    """The real ops-api app on a real SQLite file database (local E2E)."""

    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'p0_gate.db').as_posix()}",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    container.harness.store.create_schema()
    built = build_app(container.settings, container)
    with TestClient(built) as client:
        yield client, container


# ------------------------------------------------------------------ helpers


def resolve_pin(http: TestClient, package_id: str) -> HarnessPin:
    """Resolve the ACTIVE alias through the API into a pin record."""
    response = http.get(
        f"/api/harness/packages/{package_id}/aliases/active/resolve", headers=HEADERS
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    record = HarnessPin(
        package_id=payload["package_id"],
        alias=payload["alias"],
        alias_revision=payload["alias_revision"],
        version_id=payload["version_id"],
        snapshot_id=payload["snapshot_id"],
        content_hash=payload["content_hash"],
        execution_mode=payload["execution_mode"],
        risk_level=payload["risk_level"],
        resolved_at=payload["resolved_at"],
    )
    assert record.content_hash == payload["content_hash"]
    return record


def pinned_snapshot(http: TestClient, pin: HarnessPin) -> hc.HarnessSnapshot:
    """Fetch the pinned snapshot through the API and bind the payload back to
    the frozen record (evaluation then provably runs on the delivered wire
    content, not on the seed module)."""
    detail = http.get(f"/api/harness/snapshots/{pin.snapshot_id}", headers=HEADERS)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["content_hash"] == pin.content_hash
    snapshot = hc.from_payload(hc.HarnessSnapshot, body["payload"])
    assert snapshot.verify_integrity()
    return snapshot


def outcomes_by_rule(snapshot: hc.HarnessSnapshot, inputs: dict[str, Any]) -> dict[str, str]:
    """Evaluate every snapshot rule and return {rule_id: outcome}."""
    return {
        rule.rule_id: rules_eval.evaluate_rule(rule, inputs).outcome.value
        for rule in snapshot.rules
    }


def compile_candidate_through_api(
    http: TestClient, *, version: str, snapshot_id: str, threshold: float, key: str
) -> dict[str, Any]:
    """Register a follow-up source-inspection version and compile it through
    the real compile use case, changing ONLY the true-peak ceiling constant."""
    seed = si.build_source_inspection_seed()
    container = http.app.state.container
    with container.harness.unit_of_work() as uow:
        uow.versions.add(
            dataclasses.replace(
                seed.version,
                version=version,
                created_at=LATER,
                created_by="operator_local",
            )
        )
        uow.commit()

    rules: list[dict[str, Any]] = []
    for rule in seed.rules:
        payload = dict(hc.to_payload(rule))
        if payload["rule_id"].endswith("true-peak-ceiling"):
            condition = {"<=": [{"var": "measurements.true_peak_dbtp"}, threshold]}
            payload["condition"] = condition
        rules.append(payload)
    body = {
        "snapshot_id": snapshot_id,
        "primitives": [hc.to_payload(p) for p in seed.primitives],
        "rules": rules,
        "required_tools": list(seed.required_tools),
        "tool_catalog": {
            name: list(caps) for name, caps in si.SOURCE_INSPECTION_TOOL_CATALOG.items()
        },
        "compiled_at": LATER,
    }
    compiled = http.post(
        f"/api/harness/packages/{SI_PKG}/versions/{version}/compile",
        json=body,
        headers={**HEADERS, "Idempotency-Key": key},
    )
    assert compiled.status_code == 200, compiled.text
    return compiled.json()


def promote_active(http: TestClient, version_id: str, expected_revision: int, key: str) -> None:
    moved = http.post(
        f"/api/harness/packages/{SI_PKG}/aliases/active",
        json={"version_id": version_id, "expected_revision": expected_revision},
        headers={**HEADERS, "Idempotency-Key": key},
    )
    assert moved.status_code == 200, moved.text


# ------------------------------------------------- chain 1: source inspection


def test_source_inspection_e2e_chain(app: tuple[TestClient, Any]) -> None:
    http, container = app

    # seed assembly + registration through the application's SQLite registry
    registered = si.register_source_inspection(container.harness)
    assert registered.snapshot_id == si.DEFAULT_SNAPSHOT_ID

    # the registry read model carries the nested wire shape {package, versions, aliases}
    listed = http.get("/api/harness/packages", headers=HEADERS)
    assert listed.status_code == 200, listed.text
    entry = listed.json()["items"][0]
    assert entry["package"]["package_id"] == SI_PKG
    assert entry["versions"][0]["version_id"] == f"{SI_PKG}@1.0.0"
    assert entry["aliases"][0]["alias"] == "active"

    # API resolve -> immutable pin
    pin = resolve_pin(http, SI_PKG)
    assert pin.snapshot_id == si.DEFAULT_SNAPSHOT_ID
    assert pin.version_id == f"{SI_PKG}@1.0.0"

    # rule evaluation over the PINNED snapshot's delivered payload
    snapshot = pinned_snapshot(http, pin)
    healthy = {
        "measurements": {
            "true_peak_dbtp": -6.0,
            "loudness_lufs": -18.0,
            "sample_rate_hz": 48000,
        },
        "media": {"codec": "wav"},
    }
    clipping = {
        "measurements": {
            "true_peak_dbtp": 0.0,
            "loudness_lufs": -18.0,
            "sample_rate_hz": 48000,
        },
        "media": {"codec": "wav"},
    }
    healthy_outcomes = outcomes_by_rule(snapshot, healthy)
    assert set(healthy_outcomes.values()) == {"pass"}
    clipping_outcomes = outcomes_by_rule(snapshot, clipping)
    assert clipping_outcomes[f"{SI_PKG}.rule.true-peak-ceiling"] == "fail"
    # determinism: the same (rule, context) pair always yields the same result
    repeat = rules_eval.evaluate_rule(
        snapshot.rules[0], healthy
    )  # canonical order: codec-allowlist is first
    first = rules_eval.evaluate_rule(snapshot.rules[0], healthy)
    assert repeat == first

    # ---- form plan/submit (P0-07) ------------------------------------
    request = FormPlannerRequest(
        request_id="plan-e2e-source-inspection",
        goal="Inspect the recording source before processing",
        harness_snapshot_id=pin.snapshot_id,
        audio_context={"task_kind": "source_inspection", "asset_type": "audio"},
    )

    class SeedFormPlanner:
        """A planner that returns the seed's own constrained intake form."""

        planner_id = "stub.e2e/v1"

        def plan(self, plan_request: FormPlannerRequest) -> PlannerResponse:
            spec = hc.to_payload(si.build_source_inspection_seed().formspec)
            return PlannerResponse(
                planner_id=self.planner_id,
                formspec=spec,
                recommended_values={
                    "source_role": "field-recording",
                    "intended_true_peak_ceiling_dbtp": -3.0,
                },
                reason="e2e: recommend the intake defaults for a field recording",
            )

    planned = plan_or_fallback(SeedFormPlanner(), request)
    assert planned.source == "planner"
    assert planned.formspec.formspec_id == "audio.source-inspection.form.inspect-source"
    assert planned.recommended_values["source_role"] == "field-recording"

    # hostile planner output (unknown component) can never render: the
    # validate-before-use gate rejects it and the deterministic fallback wins
    class UnknownComponentPlanner:
        planner_id = "hostile.e2e/v1"

        def plan(self, plan_request: FormPlannerRequest) -> PlannerResponse:
            spec = hc.to_payload(si.build_source_inspection_seed().formspec)
            spec["fields"][0]["widget"] = "react-component"  # not in the allowlist
            return PlannerResponse(planner_id=self.planner_id, formspec=spec)

    degraded = plan_or_fallback(UnknownComponentPlanner(), request)
    assert degraded.source == "fallback"
    assert degraded.formspec.formspec_id == "form.fallback.confirm-goal"
    assert "PlannerOutputError" in degraded.fallback_reason
    # the fallback form is a pure function of the request (deterministic)
    degraded_again = plan_or_fallback(UnknownComponentPlanner(), request)
    assert degraded_again == degraded

    # server-authoritative submission + idempotency over the planned form
    store = InMemoryIdempotencyStore()
    submission = FormSubmission(
        submission_id="sub-e2e-source-inspection-1",
        formspec_id=planned.formspec.formspec_id,
        values={
            "source_role": "field-recording",
            "intended_true_peak_ceiling_dbtp": -3.0,
        },
        submitted_by="operator_local",
    )
    receipt = submit_form(store, planned.formspec, submission)
    assert receipt.accepted and not receipt.replayed
    assert receipt.normalized_values["intended_true_peak_ceiling_dbtp"] == -3.0

    replayed = submit_form(store, planned.formspec, submission)
    assert replayed.replayed and replayed.request_hash == receipt.request_hash

    hostile = FormSubmission(
        submission_id="sub-e2e-source-inspection-2",
        formspec_id=planned.formspec.formspec_id,
        values={"source_role": "vinyl"},  # not in the field's enum
    )
    with pytest.raises(SubmissionRejected):
        submit_form(store, planned.formspec, hostile)
    assert len(store) == 1  # the rejected submission stored nothing

    # ---- evidence bound to the pin ------------------------------------
    evidence = hc.OperationEvidence(
        operation_id="op.e2e.source-inspection.0001",
        trace_id="trace-e2e-0001",
        harness_snapshot_id=pin.snapshot_id,
        outcome=hc.EvidenceOutcome.COMPLETED,
        created_at=UTC,
        inputs=[dict(receipt.normalized_values)],
        observations=[{"context": "clipping-master", **clipping["measurements"]}],
        decisions=[
            {
                "rule_id": rule_id,
                "outcome": outcome,
                "severity": "blocking" if outcome == "fail" else "warning",
            }
            for rule_id, outcome in sorted(clipping_outcomes.items())
        ],
        validations=[
            {
                "formspec_id": receipt.formspec_id,
                "submission_id": receipt.submission_id,
                "request_hash": receipt.request_hash,
            }
        ],
    )
    assert evidence.harness_snapshot_id == pin.snapshot_id
    # rule-only operations never claim an AI runtime operation
    assert evidence.ai_runtime_operation_id is None
    # the evidence chain round-trips through the frozen payload codec
    restored = hc.from_payload(hc.OperationEvidence, hc.to_payload(evidence))
    assert restored == evidence


# --------------------------------------------------- chain 2: delivery QC


def test_delivery_qc_profile_matrix_e2e(app: tuple[TestClient, Any]) -> None:
    http, container = app
    dq.register_delivery_qc(container.harness)
    pin = resolve_pin(http, DQ_PKG)
    snapshot = pinned_snapshot(http, pin)
    assert len(snapshot.rules) == 9

    # one delivery, observed once, certified against different profiles
    measurements = {
        "true_peak_dbtp": -1.0,
        "loudness_lufs": -14.0,
        "sample_rate_hz": 48000,
        "channels": 2,
    }
    media = {"codec": "wav", "metadata_status": "observed"}
    observed_metadata = {"title": "Hsaing Medley", "version_id": "ver-001"}

    def context_for(profile_id: str) -> dict[str, Any]:
        """Materialize the evaluation context; an unresolvable profile id must
        NOT materialize a delivery_profile section (fail-closed seed rule)."""
        profile = dq.DELIVERY_PROFILES.get(profile_id)
        context: dict[str, Any] = {
            "measurements": dict(measurements),
            "media": dict(media),
            "metadata": {
                "missing_required_fields": (
                    dq.missing_required_metadata(profile, observed_metadata)
                    if profile is not None
                    else []
                )
            },
        }
        if profile is not None:
            context["delivery_profile"] = profile.context_parameters()
        return context

    r128 = outcomes_by_rule(snapshot, context_for("r128-broadcast"))
    streaming = outcomes_by_rule(snapshot, context_for("streaming-delivery"))
    archive = outcomes_by_rule(snapshot, context_for("archive-lossless"))

    # the SAME input diverges across profiles exactly on the loudness target:
    # -14 LUFS sits outside R 128's [-23.5, -22.5] but inside streaming's
    # [-15, -13]; the archive profile declares no window (non-applicable).
    loudness_rule = f"{DQ_PKG}.rule.profile-loudness-target"
    assert r128[loudness_rule] == "fail"
    assert streaming[loudness_rule] == "pass"
    assert archive[loudness_rule] == "pass"
    assert set(streaming.values()) == {"pass"}  # fully compliant delivery
    differing = {rule_id for rule_id in r128 if r128[rule_id] != streaming[rule_id]}
    assert differing == {loudness_rule}

    # unknown profile: no section materializes, every profile rule FAILs
    unknown = outcomes_by_rule(snapshot, context_for("does-not-exist"))
    for rule_id in dq.PROFILE_RULE_IDS:
        assert unknown[rule_id] == "fail", f"{rule_id} must fail closed without a profile"
    # profile-independent checks still evaluate on their own evidence
    assert unknown[f"{DQ_PKG}.rule.loudness-silence-gate"] == "pass"
    assert unknown[f"{DQ_PKG}.rule.metadata-probe-observed"] == "pass"
    assert unknown[f"{DQ_PKG}.rule.true-peak-digital-full-scale"] == "pass"

    # evidence for the rejected r128 delivery cites the pinned snapshot
    evidence = hc.OperationEvidence(
        operation_id="op.e2e.delivery-qc.0001",
        trace_id="trace-e2e-0002",
        harness_snapshot_id=pin.snapshot_id,
        outcome=hc.EvidenceOutcome.FAILED,
        created_at=UTC,
        inputs=[{"delivery_profile_id": "r128-broadcast"}],
        decisions=[
            {"rule_id": rule_id, "outcome": outcome} for rule_id, outcome in sorted(r128.items())
        ],
    )
    assert evidence.harness_snapshot_id == pin.snapshot_id
    assert {d["outcome"] for d in evidence.decisions} == {"pass", "fail"}


# ----------------------------------------------- chain 3: AI runtime fake path


def test_ai_runtime_fake_port_path_e2e(app: tuple[TestClient, Any]) -> None:
    http, container = app
    si.register_source_inspection(container.harness)
    pin = resolve_pin(http, SI_PKG)

    intent = "harness.source-inspection.summarize-observation"
    fake = FakeAIExecution(
        responses={intent: {"summary": "healthy field recording", "risk_notes": "none"}}
    )
    # the fake satisfies the port STRUCTURALLY: no Audio-Platform-side routing,
    # critic, judge or consensus exists anywhere on this seam
    assert isinstance(fake, ai_runtime.AIExecutionPort)

    request = ai_runtime.HarnessOperationRequest(
        operation_id="op.e2e.source-inspection.0002",
        trace_id="trace-e2e-0003",
        intent=intent,
        goal="Summarize the source inspection observations for the operator",
        harness_snapshot_id=pin.snapshot_id,
        output_schema={
            "type": "object",
            "required": ["summary", "risk_notes"],
        },
        context={
            "true_peak_dbtp": -6.0,
            "loudness_lufs": -18.0,
            "sample_rate_hz": 48000,
            "codec": "wav",
        },
        allowed_capabilities=("summarize",),
        evidence_refs=("op.e2e.source-inspection.0002.observations",),
    )
    assert ai_runtime.required_output_fields(request) == ("summary", "risk_notes")

    result = fake.execute(request)
    # trace/operation id propagation: the runtime echoes the caller identity
    assert result.operation_id == request.operation_id
    assert result.trace_id == request.trace_id
    assert result.intent == intent
    assert result.payload["summary"] == "healthy field recording"
    # deterministic fake identity minting
    assert result.ai_runtime_operation_id == f"fake:{request.operation_id}"

    # the port-result contract holds for the returned shape
    port_result = ai_runtime.AIExecutionResult(**dataclasses.asdict(result))
    assert port_result.payload == result.payload

    # failure mapping: timeout preserves the propagated ids and a stable kind
    timeout_fake = FakeAIExecution(failures={intent: "timeout"})
    with pytest.raises(FakeAIRuntimeTimeoutError) as timed_out:
        timeout_fake.execute(request)
    assert timed_out.value.kind == "timeout"
    assert timed_out.value.operation_id == request.operation_id
    assert timed_out.value.trace_id == request.trace_id

    # invalid output: a fixture missing a declared required field fails closed
    lying_fake = FakeAIExecution(responses={intent: {"summary": "ok"}})
    with pytest.raises(FakeAIRuntimeInvalidOutputError) as invalid:
        lying_fake.execute(request)
    assert invalid.value.kind == "invalid_output"
    assert invalid.value.operation_id == request.operation_id

    # the runtime-assigned id is exactly what evidence records
    evidence = hc.OperationEvidence(
        operation_id=request.operation_id,
        trace_id=request.trace_id,
        harness_snapshot_id=pin.snapshot_id,
        outcome=hc.EvidenceOutcome.COMPLETED,
        created_at=UTC,
        outputs=[dict(result.payload)],
        ai_runtime_operation_id=result.ai_runtime_operation_id,
    )
    assert evidence.ai_runtime_operation_id == f"fake:{request.operation_id}"
    assert evidence.harness_snapshot_id == request.harness_snapshot_id


# --------------------------------------------- chain 4: alias movement vs pins


def test_alias_movement_never_reaches_pinned_operations_e2e(
    app: tuple[TestClient, Any],
) -> None:
    http, container = app
    si.register_source_inspection(container.harness)

    # the operation resolves ONCE before any movement
    pin_v1 = resolve_pin(http, SI_PKG)
    assert pin_v1.alias_revision == 1
    borderline = {
        "measurements": {"true_peak_dbtp": -1.5, "loudness_lufs": -18.0, "sample_rate_hz": 48000},
        "media": {"codec": "wav"},
    }

    # a follow-up version with a stricter true-peak ceiling is compiled and
    # promoted through the guarded application use cases
    compile_candidate_through_api(
        http,
        version="1.1.0",
        snapshot_id="snapshot.audio.source-inspection-1.1.0",
        threshold=-2.0,
        key="e2e-compile-1-1-0",
    )
    promote_active(http, f"{SI_PKG}@1.1.0", expected_revision=1, key="e2e-promote-1")

    # a FRESH resolve pins the moved target
    pin_v2 = resolve_pin(http, SI_PKG)
    assert pin_v2.alias_revision == 2
    assert pin_v2.snapshot_id == "snapshot.audio.source-inspection-1.1.0"
    assert pin_v2.content_hash != pin_v1.content_hash

    # the ALREADY-PINNED operation is untouched: verification reloads by
    # snapshot_id only and the old rule set still governs its outcome
    with container.harness.unit_of_work() as uow:
        still_pinned = verify_pinned_snapshot(uow, pin_v1)
    assert still_pinned.snapshot_id == pin_v1.snapshot_id
    pinned_rules = {rule.rule_id: rule for rule in still_pinned.rules}
    ceiling_id = f"{SI_PKG}.rule.true-peak-ceiling"
    still_old = rules_eval.evaluate_rule(pinned_rules[ceiling_id], borderline)
    assert still_old.outcome is OUTCOME.PASS  # -1.5 <= -1.0 (the pinned rule)

    # while the same input under the freshly pinned stricter snapshot fails
    v2_detail = http.get(f"/api/harness/snapshots/{pin_v2.snapshot_id}", headers=HEADERS)
    assert v2_detail.status_code == 200, v2_detail.text
    v2_snapshot = hc.from_payload(hc.HarnessSnapshot, v2_detail.json()["payload"])
    v2_rules = {rule.rule_id: rule for rule in v2_snapshot.rules}
    stricter = rules_eval.evaluate_rule(v2_rules[ceiling_id], borderline)
    assert stricter.outcome is OUTCOME.FAIL  # -1.5 > -2.0 (the new rule)

    # evidence of the already-running operation keeps the original pin
    evidence = hc.OperationEvidence(
        operation_id="op.e2e.source-inspection.0003",
        trace_id="trace-e2e-0004",
        harness_snapshot_id=pin_v1.snapshot_id,
        outcome=hc.EvidenceOutcome.COMPLETED,
        created_at=UTC,
        decisions=[
            {
                "rule_id": ceiling_id,
                "outcome": still_old.outcome.value,
                "pinned_ceiling_dbtp": -1.0,
            }
        ],
    )
    assert evidence.harness_snapshot_id == "snapshot.audio.source-inspection-1.0.0"


# ------------------------------------------------------ chain 5: replay job


def test_replay_job_e2e(app: tuple[TestClient, Any], tmp_path: Path) -> None:
    http, container = app
    si.register_source_inspection(container.harness)
    baseline_pin = resolve_pin(http, SI_PKG)

    compile_candidate_through_api(
        http,
        version="1.1.0",
        snapshot_id="snapshot.audio.source-inspection-1.1.0",
        threshold=-2.0,
        key="e2e-replay-compile",
    )
    promote_active(http, f"{SI_PKG}@1.1.0", expected_revision=1, key="e2e-replay-promote")
    candidate_pin = resolve_pin(http, SI_PKG)
    assert candidate_pin.snapshot_id != baseline_pin.snapshot_id

    def pin_payload(pin: HarnessPin) -> dict[str, Any]:
        return {
            "package_id": pin.package_id,
            "alias": pin.alias.value,
            "alias_revision": pin.alias_revision,
            "version_id": pin.version_id,
            "snapshot_id": pin.snapshot_id,
            "content_hash": pin.content_hash,
            "execution_mode": pin.execution_mode.value,
            "risk_level": pin.risk_level.value,
            "resolved_at": pin.resolved_at,
        }

    cases = json.loads(REPLAY_CASES.read_text(encoding="utf-8"))["cases"]
    job = container.service.repository.create_job(
        kind="harness.replay",
        queue="cpu-short",
        payload={
            "package_id": SI_PKG,
            "replay_id": "replay.e2e.source-inspection",
            "baseline_pin": pin_payload(baseline_pin),
            "candidate_pin": pin_payload(candidate_pin),
            "cases": cases,
        },
        requested_by="operator_local",
        idempotency_key="e2e-replay-1",
        correlation_id="corr-e2e-1",
        max_attempts=3,
    )
    job_id = str(job["id"])

    # the real worker handler: claim -> replay -> report on disk -> finish
    finished = run_harness_replay(
        container.service, job_id, registry=container.harness, report_root=tmp_path
    )
    assert finished["state"] == "succeeded", finished
    result = finished["result"]
    assert result["replay_id"] == "replay.e2e.source-inspection"
    assert result["baseline_snapshot_id"] == baseline_pin.snapshot_id
    assert result["candidate_snapshot_id"] == candidate_pin.snapshot_id

    # baseline diff correctness: the ONLY decision change is the borderline
    # case crossing the new -2.0 dBTP ceiling
    assert result["diff_count"] == 1
    report_file = tmp_path / "replay.e2e.source-inspection.json"
    report = hreplay.report_from_payload(json.loads(report_file.read_text(encoding="utf-8")))
    assert report.report_hash == result["report_hash"]
    assert report.diffs == (
        hreplay.ReplayCaseDiff(
            case_id="case.studio-reference.borderline-peak",
            rule_id=f"{SI_PKG}.rule.true-peak-ceiling",
            kind=hreplay.ReplayDiffKind.OUTCOME_CHANGED,
            baseline_outcome="pass",
            candidate_outcome="fail",
        ),
    )

    # reproducibility: rerunning the pure core over the same pins is
    # byte-identical, and a redelivered terminal job performs no work
    case_set = {
        "schema": hreplay.REPLAY_CASES_SCHEMA,
        "package_id": SI_PKG,
        "cases": cases,
    }
    spec = hreplay.ReplayRunSpec(
        replay_id="replay.e2e.source-inspection",
        package_id=SI_PKG,
        baseline=baseline_pin,
        candidate=candidate_pin,
        cases=hreplay.load_case_set(case_set),
    )
    with container.harness.unit_of_work() as uow:
        core_report = hreplay.run_replay(spec, uow)
    assert report_file.read_bytes() == hreplay.canonical_report_bytes(core_report)

    redelivered = run_harness_replay(
        container.service, job_id, registry=container.harness, report_root=tmp_path
    )
    assert redelivered["state"] == "succeeded"
    assert report_file.read_bytes() == hreplay.canonical_report_bytes(core_report)
