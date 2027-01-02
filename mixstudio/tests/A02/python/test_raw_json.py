"""Red-first strict raw JSON and unsafe-number tests for MSR3-A02."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from mixstudio_ports import (
    ERROR_STATUS,
    canonical_json,
    compute_input_hash,
    compute_plan_digest,
    parse_contract_json,
    validate_clip,
    validate_command,
    validate_event_for_command,
    validate_ipc_response,
    validate_plan,
    validate_project_spec,
    validate_raw_json,
    validate_span,
    validate_task,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
AD = json.loads((FIXTURES_DIR / "ad-umbrella-12s.json").read_text(encoding="utf-8"))
SHOT3 = AD["plan"]["clips"][2]
CONFIRM_ITEM = next(item for item in AD["commands"] if item["command"]["type"] == "Confirm")
CONFIRM_EVENT = next(
    event for event in AD["events"] if event["commandId"] == CONFIRM_ITEM["command"]["id"]
)


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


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


def test_raw_json_text_rejects_float_tick_tokens() -> None:
    assert_fail(
        validate_span('{"start":150.0,"end":225}'),
        "INVALID_SCHEMA",
        "$.start",
        "not-safe-integer",
    )
    assert_fail(
        validate_span('{"start":0,"end":225.0}'),
        "INVALID_SCHEMA",
        "$.end",
        "not-safe-integer",
    )
    assert_fail(
        validate_span('{"start":1.5e2,"end":225}'),
        "INVALID_SCHEMA",
        "$.start",
        "not-safe-integer",
    )
    assert_fail(
        validate_span('{"start":0,"end":9007199254740993}'),
        "INVALID_SCHEMA",
        "$.end",
        "not-safe-integer",
    )
    assert_ok(validate_span('{"start":288000,"end":432000}'))


def test_raw_json_text_rejects_float_ticks_across_types() -> None:
    clip_raw = compact(SHOT3).replace('"sourceIn":0', '"sourceIn":0.0')
    assert clip_raw != compact(SHOT3)
    assert_fail(validate_clip(clip_raw), "INVALID_SCHEMA", "$.sourceIn", "not-safe-integer")

    task = AD["plan"]["tasks"][0]
    task_raw = compact(task).replace('"planRev":1', '"planRev":1.0')
    assert task_raw != compact(task)
    assert_fail(validate_task(task_raw), "INVALID_SCHEMA", "$.planRev", "not-safe-integer")

    command = CONFIRM_ITEM["command"]
    command_raw = compact(command).replace('"expectedRev":6', '"expectedRev":6.0')
    assert command_raw != compact(command)
    assert_fail(
        validate_command(command_raw), "INVALID_SCHEMA", "$.expectedRev", "not-safe-integer"
    )

    spec = AD["project"]["spec"]
    spec_raw = compact(spec).replace('"sampleRate":48000', '"sampleRate":48000.0')
    assert spec_raw != compact(spec)
    assert_fail(
        validate_project_spec(spec_raw), "INVALID_SCHEMA", "$.sampleRate", "not-safe-integer"
    )

    plan_raw = compact(AD["plan"]).replace('"sourceIn":0', '"sourceIn":0.0')
    assert plan_raw != compact(AD["plan"])
    assert_fail(
        validate_plan(plan_raw), "INVALID_SCHEMA", "$.clips[0].sourceIn", "not-safe-integer"
    )


def test_free_form_json_rejects_unsafe_numbers_and_allows_finite_floats() -> None:
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"opacity": 9007199254740993}}),
        "INVALID_SCHEMA",
        "$.transforms.opacity",
        "not-safe-integer",
    )
    assert_ok(validate_clip({**SHOT3, "transforms": {"opacity": 0.5}}))
    assert_ok(
        validate_clip({**SHOT3, "transforms": {"opacity": 1.0, "fade": 1e-7, "mix": 1.5e2}})
    )
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"opacity": 1e16}}),
        "INVALID_SCHEMA",
        "$.transforms.opacity",
        "not-safe-integer",
    )
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"opacity": float("nan")}}),
        "INVALID_SCHEMA",
        "$.transforms.opacity",
        "not-safe-integer",
    )
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"nested": {"values": [1, 9007199254740993]}}}),
        "INVALID_SCHEMA",
        "$.transforms.nested.values[1]",
        "not-safe-integer",
    )
    assert_ok(validate_clip({**SHOT3, "transforms": {"opacity": 1, "gainDb": -6}}))

    bad_clip = {**SHOT3, "transforms": {"nested": {"values": [1, 9007199254740993]}}}
    bad_plan = {
        **AD["plan"],
        "clips": [bad_clip if clip["id"] == SHOT3["id"] else clip for clip in AD["plan"]["clips"]],
    }
    assert_fail(
        validate_plan(bad_plan),
        "INVALID_SCHEMA",
        "$.clips[2].transforms.nested.values[1]",
        "not-safe-integer",
    )

    raw_with_unsafe = compact(SHOT3).replace(
        '"transforms":{', '"transforms":{"gain":9007199254740993,'
    )
    assert raw_with_unsafe != compact(SHOT3)
    assert_fail(
        validate_clip(raw_with_unsafe),
        "INVALID_SCHEMA",
        "$.transforms.gain",
        "not-safe-integer",
    )

    raw_with_float = compact(SHOT3).replace(
        '"transforms":{', '"transforms":{"opacity":0.5,"gain":1.0,"fade":1e-7,"mix":1.5e2,'
    )
    assert_ok(validate_clip(raw_with_float))
    raw_with_overflow = compact(SHOT3).replace(
        '"transforms":{', '"transforms":{"opacity":1e16,'
    )
    assert_fail(
        validate_clip(raw_with_overflow),
        "INVALID_SCHEMA",
        "$.transforms.opacity",
        "not-safe-integer",
    )


def test_canonical_hashing_normalizes_floats_and_rejects_unsafe_numbers() -> None:
    assert canonical_json({"n": 0.5}) == '{"n":0.5}'
    assert canonical_json({"n": 1.0}) == '{"n":1}'
    assert canonical_json({"n": 1e-7}) == '{"n":1e-7}'
    assert canonical_json({"n": 1.5e2}) == '{"n":150}'
    with pytest.raises(ValueError):
        canonical_json({"n": 9007199254740993})
    with pytest.raises(ValueError):
        canonical_json({"n": 9007199254740992})
    with pytest.raises(ValueError):
        canonical_json({"n": 1e16})
    with pytest.raises(ValueError):
        canonical_json({"n": float("inf")})
    with pytest.raises(ValueError):
        canonical_json({"n": float("nan")})
    bad_clip = {**SHOT3, "transforms": {"opacity": 9007199254740993}}
    bad_plan = {
        **AD["plan"],
        "clips": [bad_clip if clip["id"] == SHOT3["id"] else clip for clip in AD["plan"]["clips"]],
    }
    with pytest.raises(ValueError):
        compute_plan_digest(bad_plan)
    command = {**CONFIRM_ITEM["command"], "payload": {"plan": bad_plan}}
    with pytest.raises(ValueError):
        compute_input_hash(command)


def test_event_contract_mismatch_maps_to_422_and_ipc_response() -> None:
    assert ERROR_STATUS["EVENT_CONTRACT_MISMATCH"] == 422
    wrong_hash = hashlib.sha256(b"wrong").hexdigest()
    mismatch = validate_event_for_command(
        CONFIRM_ITEM["command"], {**CONFIRM_EVENT, "inputHash": wrong_hash}
    )
    assert_fail(
        mismatch,
        "EVENT_CONTRACT_MISMATCH",
        "$.inputHash",
        "input-hash-mismatch",
    )
    assert ERROR_STATUS[mismatch["errors"][0]["code"]] == 422

    error_response = {
        "schemaVersion": "1",
        "status": "error",
        "op": "SubmitCommand",
        "error": {
            "code": "EVENT_CONTRACT_MISMATCH",
            "status": 422,
            "message": "event does not match command",
            "object": CONFIRM_ITEM["command"]["id"],
            "recovery": "rebuild the event from the submitted command and replay",
        },
    }
    assert_ok(validate_ipc_response(error_response))
    assert_fail(
        validate_ipc_response(
            {**error_response, "error": {**error_response["error"], "status": 409}}
        ),
        "INVALID_SCHEMA",
        "$.error.status",
        "status-mismatch",
    )


def test_parse_contract_json_and_validate_raw_json_are_strict() -> None:
    assert parse_contract_json('{"a":1,"b":[-6,0,9007199254740991],"c":"x"}') == {
        "ok": True,
        "value": {"a": 1, "b": [-6, 0, 9007199254740991], "c": "x"},
    }
    assert parse_contract_json("0") == {"ok": True, "value": 0}
    assert parse_contract_json("\"150.0\"") == {"ok": True, "value": "150.0"}
    parsed_float = parse_contract_json('{"a":150.0}')
    assert parsed_float["ok"] is True
    assert canonical_json(parsed_float["value"]) == '{"a":150}'
    parsed_exp = parse_contract_json('{"a":1e2}')
    assert parsed_exp["ok"] is True
    assert canonical_json(parsed_exp["value"]) == '{"a":100}'
    parsed_nested = parse_contract_json('{"a":{"b":[1,2.0]}}')
    assert parsed_nested["ok"] is True
    assert canonical_json(parsed_nested["value"]) == '{"a":{"b":[1,2]}}'
    assert_fail(
        parse_contract_json('{"a":9007199254740993}'),
        "INVALID_SCHEMA",
        "$.a",
        "not-safe-integer",
    )
    assert_fail(
        parse_contract_json('{"a":1e16}'), "INVALID_SCHEMA", "$.a", "not-safe-integer"
    )
    assert_fail(
        parse_contract_json('{"a":1e-400}'), "INVALID_SCHEMA", "$.a", "not-safe-integer"
    )
    assert_fail(parse_contract_json('{"a":01}'), "INVALID_SCHEMA", "$", "invalid-json")
    assert_fail(parse_contract_json(""), "INVALID_SCHEMA", "$", "invalid-json")
    assert_fail(parse_contract_json(150), "INVALID_SCHEMA", "$", "expected-string")

    assert_ok(validate_raw_json("Span", '{"start":0,"end":1}'))
    assert_fail(
        validate_raw_json("Span", '{"start":150.0,"end":225}'),
        "INVALID_SCHEMA",
        "$.start",
        "not-safe-integer",
    )
    assert_fail(
        validate_raw_json("Clip", raw_clip_with_float_sourcein()),
        "INVALID_SCHEMA",
        "$.sourceIn",
        "not-safe-integer",
    )
    assert_fail(
        validate_raw_json("NoSuchType", '{"start":0,"end":1}'),
        "INVALID_SCHEMA",
        "$",
        "unknown-type",
    )
    assert_fail(
        validate_raw_json("Span", 150), "INVALID_SCHEMA", "$", "expected-string"
    )

    for name in ("ad-umbrella-12s.json", "audio-only-17s.json", "media-adaptation.json"):
        raw_text = (FIXTURES_DIR / name).read_text(encoding="utf-8")
        parsed = parse_contract_json(raw_text)
        assert parsed["ok"] is True, (name, parsed)
        fixture = json.loads(raw_text)
        assert_ok(validate_raw_json("Plan", compact(fixture["plan"])))

    raw_float_value = parse_contract_json("150.0")
    assert raw_float_value["ok"] is True
    assert canonical_json(raw_float_value["value"]) == "150"
    assert_ok(
        validate_raw_json(
            "Clip", compact(SHOT3).replace('"transforms":{', '"transforms":{"opacity":0.5,')
        )
    )


def raw_clip_with_float_sourcein() -> str:
    return compact(SHOT3).replace('"sourceIn":0', '"sourceIn":0.0')
