"""Python-side schema v1 validation and fixture coverage for MSR3-A02."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mixstudio_ports import (
    COMMAND_EVENTS,
    COMMAND_TYPES,
    DEFINITION_SHA256,
    SCHEMA_VERSION,
    canonical_json,
    compute_input_hash,
    compute_plan_digest,
    compute_timebase,
    decide_idempotency,
    frame_range_to_span,
    validate_chat_request,
    validate_clip,
    validate_command,
    validate_command_result,
    validate_command_submission,
    validate_event,
    validate_event_for_command,
    validate_ipc_request,
    validate_ipc_response,
    validate_link,
    validate_plan,
    validate_project_projection,
    validate_project_spec,
    validate_proposal,
    validate_ref,
    validate_span,
    validate_sse_frame,
    validate_task,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
FIXTURE_NAMES = ["ad-umbrella-12s.json", "audio-only-17s.json", "media-adaptation.json"]


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def assert_ok(verdict: dict[str, Any]) -> None:
    assert verdict == {"ok": True}, verdict


def assert_fail(
    verdict: dict[str, Any],
    code: str | None = None,
    path: str | None = None,
    detail: str | None = None,
) -> None:
    assert verdict["ok"] is False, verdict
    first = verdict["errors"][0]
    if code is not None:
        assert first["code"] == code, verdict
    if path is not None:
        assert first["path"] == path, verdict
    if detail is not None:
        assert first["detail"] == detail, verdict


def find_command(fixture: dict[str, Any], command_type: str) -> dict[str, Any]:
    for item in fixture["commands"]:
        if item["command"]["type"] == command_type:
            return item
    raise AssertionError(f"missing command {command_type}")


def test_generated_identity_and_version() -> None:
    assert SCHEMA_VERSION == "1"
    assert len(DEFINITION_SHA256) == 64
    assert len(COMMAND_TYPES) == 12
    assert len(COMMAND_EVENTS) == 12


def test_three_fixture_files_are_isolated_and_valid_in_python() -> None:
    assert sorted(path.name for path in FIXTURES_DIR.iterdir()) == sorted(FIXTURE_NAMES)
    fixtures = {name: load_fixture(name) for name in FIXTURE_NAMES}
    expected = {
        "ad-umbrella-12s.json": ("ad", "J1"),
        "audio-only-17s.json": ("audio", "J4"),
        "media-adaptation.json": ("media-adaptation", "J5"),
    }
    for name, fixture in fixtures.items():
        meta = fixture["meta"]
        assert meta["fixture"] is True
        assert meta["synthetic"] is True
        assert meta["realEvidence"] is False
        assert meta["kind"] == expected[name][0]
        assert meta["journey"] == expected[name][1]
        assert "Synthetic schema-only contract fixture" in meta["note"]

        assert_ok(validate_project_spec(fixture["project"]["spec"]))
        assert_ok(validate_project_projection(fixture["project"]))
        assert_ok(validate_plan(fixture["plan"]))
        assert fixture["project"]["planDigest"] == compute_plan_digest(fixture["plan"])

        for item in fixture["commands"]:
            assert_ok(validate_command(item["command"]))
            assert_ok(validate_command_submission(item["command"], item["context"]))
        assert len(fixture["events"]) == len(fixture["commands"])
        for index, event in enumerate(fixture["events"]):
            item = next(
                entry
                for entry in fixture["commands"]
                if entry["command"]["id"] == event["commandId"]
            )
            assert event["seq"] == index + 1
            assert event["inputHash"] == compute_input_hash(item["command"])
            assert_ok(validate_event(event))
            assert_ok(validate_event_for_command(item["command"], event))
        for request in fixture["ipc"]["requests"]:
            assert_ok(validate_ipc_request(request))
        for response in fixture["ipc"]["responses"]:
            assert_ok(validate_ipc_response(response))
        chat = next(request for request in fixture["ipc"]["requests"] if request["op"] == "Chat")
        assert_ok(validate_chat_request(chat, fixture["ipc"]["chatContext"]))
        for response in fixture["ipc"]["responses"]:
            if response["status"] == "ok" and response["op"] == "SubmitCommand":
                assert_ok(validate_command_result(response["result"]))
            if response["status"] == "ok" and response["op"] == "Chat":
                for proposal in response["result"]["proposals"]:
                    assert_ok(validate_proposal(proposal))
            if response["status"] == "ok" and response["op"] == "StreamEvents":
                for frame in response["result"]["frames"]:
                    assert_ok(validate_sse_frame(frame))

    assert fixtures["ad-umbrella-12s.json"]["tick"]["expectedSpan"] == {
        "start": 288000,
        "end": 432000,
    }
    assert fixtures["audio-only-17s.json"]["project"]["spec"]["durationTicks"] == 816000
    media = fixtures["media-adaptation.json"]
    assert media["meta"]["sourceMutable"] is False
    assert media["meta"]["sourceDigest"] == media["project"]["sourceRefs"][0]["digest"]


def test_all_twelve_command_types_are_covered_by_fixtures() -> None:
    found: set[str] = set()
    events: set[str] = set()
    for name in FIXTURE_NAMES:
        fixture = load_fixture(name)
        found.update(item["command"]["type"] for item in fixture["commands"])
        events.update(event["type"] for event in fixture["events"])
    assert found == set(COMMAND_TYPES)
    assert events == set(COMMAND_EVENTS.values())


def test_negative_schema_cases_fail_closed_without_unknown_passing() -> None:
    ad = load_fixture("ad-umbrella-12s.json")
    clip = ad["plan"]["clips"][2]
    link = ad["plan"]["links"][0]
    task_item = ad["plan"]["tasks"][0]
    confirm_item = find_command(ad, "Confirm")
    confirm = confirm_item["command"]
    context = confirm_item["context"]

    assert_fail(validate_span({"start": 150.5, "end": 225}), "INVALID_SCHEMA", "$.start")
    assert_fail(validate_span({"start": 150.0, "end": 225}), "INVALID_SCHEMA", "$.start")
    assert_fail(validate_span({"start": True, "end": 225}), "INVALID_SCHEMA", "$.start")
    assert_fail(validate_span({"start": 0, "end": 9007199254740992}), path="$.end")
    assert_fail(validate_span({"start": 10, "end": 10}), "INVALID_SCHEMA", "$.end", "span-order")
    assert_fail(validate_span({"start": 0, "end": 10, "extra": 1}), path="$.extra")
    assert_fail(
        validate_ref({"resourceId": "", "versionId": "v", "digest": "a" * 64}), path="$.resourceId"
    )
    assert_fail(validate_clip({**clip, "id": ""}), path="$.id")
    assert_fail(validate_clip({**clip, "span": {"start": 0.5, "end": 10}}), path="$.span.start")
    assert_fail(validate_clip({**clip, "extra": 1}), path="$.extra")
    assert_fail(validate_link({**link, "to": link["from"]}), path="$.to", detail="self-link")
    assert_fail(validate_task({**task_item, "id": ""}), path="$.id")
    assert_fail(
        validate_task({**task_item, "dependsOn": [task_item["id"]]}), detail="self-dependency"
    )

    assert_fail(validate_command({**confirm, "type": "DeleteProject"}), "INVALID_SCHEMA", "$.type")
    assert_fail(validate_command({**confirm, "extra": True}), path="$.extra")
    assert_fail(validate_command({**confirm, "id": ""}), path="$.id")
    assert_fail(validate_command({**confirm, "expectedRev": 3.5}), path="$.expectedRev")
    assert_fail(validate_command({**confirm, "planDigest": "bad"}), path="$.planDigest")
    without_digest = {key: value for key, value in confirm.items() if key != "planDigest"}
    assert_fail(validate_command(without_digest), path="$.planDigest", detail="missing-field")

    assert_fail(
        validate_command_submission({**confirm, "scope": ["*"]}, context),
        "INVALID_SCHEMA",
    )
    assert_fail(
        validate_command_submission(confirm, {**context, "authorizedScope": []}),
        "DENIED",
        detail="scope-not-granted",
    )
    assert_fail(
        validate_command_submission(confirm, {**context, "currentRev": 99}),
        "STALE_REV",
    )
    assert_fail(
        validate_command_submission(confirm, {**context, "currentPlanDigest": "0" * 64}),
        "INVALID_PLAN",
        detail="plan-digest-mismatch",
    )
    assert_fail(
        validate_command_submission(confirm, {**context, "projectId": "proj-other"}),
        "DENIED",
        detail="project-mismatch",
    )

    dangling_link = {"from": "task-shots", "to": "ghost", "kind": "uses", "hard": True}
    dangling = {**ad["plan"], "links": [*ad["plan"]["links"], dangling_link]}
    assert_fail(validate_plan(dangling), "INVALID_PLAN", detail="dangling-reference")
    cyclic_tasks = [
        {**ad["plan"]["tasks"][0], "dependsOn": ["task-mix"]},
        *[
            {**entry, "dependsOn": ["task-shots"]} if entry["id"] == "task-mix" else entry
            for entry in ad["plan"]["tasks"][1:]
        ],
    ]
    assert_fail(
        validate_plan({**ad["plan"], "tasks": cyclic_tasks}),
        "INVALID_PLAN",
        detail="dependency-cycle",
    )
    duplicate_tasks = [
        ad["plan"]["tasks"][0],
        dict(ad["plan"]["tasks"][0]),
        *ad["plan"]["tasks"][1:],
    ]
    assert_fail(
        validate_plan({**ad["plan"], "tasks": duplicate_tasks}),
        "INVALID_PLAN",
        detail="duplicate-id",
    )

    event = ad["events"][2]
    assert_fail(validate_event({**event, "type": "UnknownEvent"}), path="$.type")
    assert_fail(validate_event({**event, "seq": 0}), path="$.seq")
    assert_fail(
        validate_event_for_command(confirm, {**event, "inputHash": "0" * 64}),
        "EVENT_CONTRACT_MISMATCH",
        detail="input-hash-mismatch",
    )
    assert_fail(validate_ipc_request({"schemaVersion": "1", "op": "DeleteProject"}), path="$.op")
    assert_fail(
        validate_ipc_response({"schemaVersion": "1", "status": "ok", "op": "GetProject"}),
        path="$.result",
    )


def test_canonical_json_and_hashes_are_deterministic() -> None:
    assert canonical_json({"b": 1, "a": [True, None, "x"]}) == '{"a":[true,null,"x"],"b":1}'
    assert canonical_json({"z": 1.0, "a": 0.5}) == '{"a":0.5,"z":1}'
    assert canonical_json(1e-7) == "1e-7"
    assert canonical_json(1e21) == "1e+21"
    assert canonical_json(-0.0) == "0"
    assert canonical_json(12345.6789) == "12345.6789"

    ad = load_fixture("ad-umbrella-12s.json")
    command = find_command(ad, "Confirm")["command"]
    digest = compute_plan_digest(ad["plan"])
    assert digest == ad["project"]["planDigest"]
    assert compute_input_hash(command) == compute_input_hash({**command, "id": "cmd-other"})
    assert compute_input_hash(command) != compute_input_hash({**command, "expectedRev": 99})
    assert decide_idempotency(None, command)["decision"] == "NEW"
    assert decide_idempotency(compute_input_hash(command), command)["decision"] == "REPLAY"
    conflict = decide_idempotency("0" * 64, command)
    assert conflict["decision"] == "CONFLICT"
    assert conflict["code"] == "IDEMPOTENCY_CONFLICT"
    assert compute_timebase({"numerator": 25, "denominator": 1}, 48000)["value"] == {
        "timebase": 48000,
        "ticksPerFrame": 1920,
    }
    assert frame_range_to_span(150, 225, {"numerator": 25, "denominator": 1}, 48000)["value"] == {
        "start": 288000,
        "end": 432000,
    }
