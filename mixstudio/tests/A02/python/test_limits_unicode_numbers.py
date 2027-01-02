"""Red-first limits, UTF-16 canonical strings and finite float transforms tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from mixstudio_ports import (
    MAX_ABS_NUMBER,
    MAX_BYTES,
    MAX_DEPTH,
    MAX_SAFE_INTEGER,
    canonical_json,
    compute_plan_digest,
    parse_contract_json,
    validate_clip,
    validate_command,
    validate_plan,
    validate_project_spec,
    validate_span,
    validate_task,
)

ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
DEFINITION_PATH = ROOT / "packages" / "ports" / "contract" / "schema-v1.definition.json"
README_PATH = ROOT / "packages" / "ports" / "README.md"
AD = json.loads((FIXTURES_DIR / "ad-umbrella-12s.json").read_text(encoding="utf-8"))
SHOT3 = AD["plan"]["clips"][2]
CONFIRM = next(item["command"] for item in AD["commands"] if item["command"]["type"] == "Confirm")


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def nested_array(depth: int) -> Any:
    value: Any = 1
    for _ in range(depth):
        value = [value]
    return value


def clip_with_total_depth(total_depth: int) -> dict[str, Any]:
    return {**SHOT3, "transforms": {"nested": nested_array(total_depth - 2)}}


def assert_ok(verdict: dict[str, Any]) -> None:
    assert verdict.get("ok") is True, verdict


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


def test_limits_and_host_raw_json_docs_are_declared() -> None:
    definition = json.loads(DEFINITION_PATH.read_text(encoding="utf-8"))
    assert definition["limits"] == {
        "maxDepth": 256,
        "maxBytes": 1_000_000,
        "maxAbsNumber": 9_007_199_254_740_991,
    }
    assert MAX_DEPTH == definition["limits"]["maxDepth"]
    assert MAX_BYTES == definition["limits"]["maxBytes"]
    assert MAX_ABS_NUMBER == definition["limits"]["maxAbsNumber"]
    assert MAX_SAFE_INTEGER == definition["limits"]["maxAbsNumber"]
    readme = README_PATH.read_text(encoding="utf-8")
    assert "Host raw JSON boundary" in readme
    assert "parseContractJson" in readme
    assert "parse_contract_json" in readme


def test_depth_255_256_257_raw_object_and_canonical_parity() -> None:
    assert_ok(parse_contract_json("[" * 255 + "1" + "]" * 255))
    assert_ok(parse_contract_json("[" * 256 + "1" + "]" * 256))
    assert_fail(
        parse_contract_json("[" * 257 + "1" + "]" * 257),
        "INVALID_SCHEMA",
        "$",
        "max-depth-exceeded",
    )
    assert_fail(
        parse_contract_json("[" * 5000 + "1" + "]" * 5000),
        "INVALID_SCHEMA",
        "$",
        "max-depth-exceeded",
    )

    assert isinstance(canonical_json(nested_array(256)), str)
    with pytest.raises(ValueError, match="MAX_DEPTH_EXCEEDED"):
        canonical_json(nested_array(257))
    with pytest.raises(ValueError, match="MAX_DEPTH_EXCEEDED"):
        canonical_json(nested_array(5000))

    clip256 = clip_with_total_depth(256)
    clip257 = clip_with_total_depth(257)
    assert_ok(validate_clip(clip256))
    assert_ok(validate_clip(compact(clip256)))
    assert_fail(validate_clip(clip257), "INVALID_SCHEMA", "$", "max-depth-exceeded")
    assert_fail(validate_clip(compact(clip257)), "INVALID_SCHEMA", "$", "max-depth-exceeded")
    assert isinstance(canonical_json(clip256), str)
    with pytest.raises(ValueError, match="MAX_DEPTH_EXCEEDED"):
        canonical_json(clip257)
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"nested": nested_array(5000)}}),
        "INVALID_SCHEMA",
        "$",
        "max-depth-exceeded",
    )


def test_bytes_1_000_000_boundary_raw_object_and_canonical_parity() -> None:
    exact = 1_000_000
    raw_exact = '{"a":"' + "x" * (exact - 8) + '"}'
    raw_over = '{"a":"' + "x" * (exact - 7) + '"}'
    assert len(raw_exact.encode("utf-8")) == exact
    assert len(raw_over.encode("utf-8")) == exact + 1
    assert_ok(parse_contract_json(raw_exact))
    assert_fail(parse_contract_json(raw_over), "INVALID_SCHEMA", "$", "max-bytes-exceeded")

    raw_uni_exact = '{"a":"' + "中" * 333330 + 'xx"}'
    raw_uni_over = '{"a":"' + "中" * 333331 + '"}'
    assert len(raw_uni_exact.encode("utf-8")) == exact
    assert len(raw_uni_over.encode("utf-8")) == exact + 1
    assert_ok(parse_contract_json(raw_uni_exact))
    assert_fail(parse_contract_json(raw_uni_over), "INVALID_SCHEMA", "$", "max-bytes-exceeded")
    emoji_exact = {"a": "😀" * 249998}
    emoji_over = {"a": "😀" * 249997 + "xxxxx"}
    assert len(canonical_json(emoji_exact).encode("utf-8")) == exact
    with pytest.raises(ValueError, match="MAX_BYTES_EXCEEDED"):
        canonical_json(emoji_over)

    canon_exact = canonical_json({"a": "x" * (exact - 8)})
    assert len(canon_exact.encode("utf-8")) == exact
    with pytest.raises(ValueError, match="MAX_BYTES_EXCEEDED"):
        canonical_json({"a": "x" * (exact - 7)})

    base = {**SHOT3, "transforms": {"pad": ""}}
    base_bytes = len(compact(base).encode("utf-8"))
    clip_exact = {**SHOT3, "transforms": {"pad": "x" * (exact - base_bytes)}}
    clip_over = {**SHOT3, "transforms": {"pad": "x" * (exact + 1 - base_bytes)}}
    assert len(compact(clip_exact).encode("utf-8")) == exact
    assert_ok(validate_clip(clip_exact))
    assert_ok(validate_clip(compact(clip_exact)))
    assert_fail(validate_clip(clip_over), "INVALID_SCHEMA", "$", "max-bytes-exceeded")
    assert_fail(
        validate_clip(compact(clip_over)), "INVALID_SCHEMA", "$", "max-bytes-exceeded"
    )
    assert len(canonical_json(clip_exact).encode("utf-8")) == exact
    with pytest.raises(ValueError, match="MAX_BYTES_EXCEEDED"):
        canonical_json(clip_over)


def test_cyclic_in_memory_values_fail_closed() -> None:
    cyclic: dict[str, Any] = {"a": 1}
    cyclic["self"] = cyclic
    assert_fail(
        validate_clip({**SHOT3, "transforms": cyclic}),
        "INVALID_SCHEMA",
        "$",
        "cyclic-value",
    )
    with pytest.raises(ValueError, match="CYCLIC_VALUE"):
        canonical_json(cyclic)


def test_canonical_strings_follow_utf16_json_stringify_semantics() -> None:
    assert canonical_json("\ud800") == '"\\ud800"'
    assert canonical_json("\udfff") == '"\\udfff"'
    assert canonical_json("\ud83d\ude00") == '"😀"'
    assert canonical_json("😀") == '"😀"'
    assert canonical_json("中文") == '"中文"'
    assert canonical_json("\b\f\n\r\t\x01") == '"\\b\\f\\n\\r\\t\\u0001"'
    assert canonical_json({"😀": "中"}) == '{"😀":"中"}'
    assert canonical_json({"\ud800": 1, "中": 2, "😀": 3}) == '{"中":2,"\\ud800":1,"😀":3}'
    assert canonical_json({"a": "\ud800"}) == '{"a":"\\ud800"}'
    assert canonical_json({"a": "\ud800"}).encode("utf-8") == b'{"a":"\\ud800"}'
    digest = compute_plan_digest({"a": "\ud800"})
    expected = hashlib.sha256(canonical_json({"a": "\ud800"}).encode("utf-8")).hexdigest()
    assert digest == expected
    with_lone = {**SHOT3, "transforms": {"label": "a\ud800b😀中"}}
    assert_ok(validate_clip(with_lone))
    assert isinstance(compute_plan_digest({**AD["plan"], "clips": [with_lone]}), str)


def test_finite_floats_in_transforms_and_raw_in_memory_hash_parity() -> None:
    transforms = {
        "opacity": 0.5,
        "gain": 1.0,
        "fade": 1e-7,
        "mix": 1.5e2,
        "neg": -0.5,
        "nz": -0.0,
        "nested": [0.1, 1e-6, 1.2e-7],
    }
    float_clip = {**SHOT3, "transforms": transforms}
    assert_ok(validate_clip(float_clip))
    raw_transforms = (
        '{"opacity":0.5,"gain":1.0,"fade":1e-7,"mix":1.5e2,'
        '"neg":-0.5,"nz":-0.0,"nested":[0.1,1e-6,1.2e-7]}'
    )
    raw_clip = compact(SHOT3)
    start = raw_clip.index('"transforms":')
    end = raw_clip.index("}", start) + 1
    raw_clip = raw_clip[:start] + '"transforms":' + raw_transforms + raw_clip[end:]
    assert raw_clip != compact(SHOT3)
    assert_ok(validate_clip(raw_clip))
    parsed = parse_contract_json(raw_clip)
    assert parsed["ok"] is True, parsed
    assert canonical_json(parsed["value"]) == canonical_json(float_clip)
    assert compute_plan_digest(parsed["value"]) == compute_plan_digest(float_clip)

    assert parse_contract_json('{"a":150.0}')["ok"] is True
    assert parse_contract_json('{"a":1.5e2}')["ok"] is True
    assert parse_contract_json('{"a":1e-7}')["ok"] is True
    assert parse_contract_json('{"a":-0.0}')["ok"] is True
    assert_fail(parse_contract_json('{"a":1e16}'), "INVALID_SCHEMA", "$.a", "not-safe-integer")
    assert_fail(parse_contract_json('{"a":1e-400}'), "INVALID_SCHEMA", "$.a", "not-safe-integer")
    assert_fail(
        parse_contract_json('{"a":9007199254740993}'),
        "INVALID_SCHEMA",
        "$.a",
        "not-safe-integer",
    )

    assert canonical_json(0.5) == "0.5"
    assert canonical_json(1.0) == "1"
    assert canonical_json(1e-7) == "1e-7"
    assert canonical_json(1.5e2) == "150"
    assert canonical_json(-0.0) == "0"
    assert canonical_json(-0.5) == "-0.5"
    assert canonical_json(0.1) == "0.1"
    assert canonical_json(1e-6) == "0.000001"
    assert canonical_json(1.2e-7) == "1.2e-7"
    assert canonical_json(9007199254740991.0) == "9007199254740991"
    for bad in (1e16, float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="CANONICAL_NON_SAFE_NUMBER"):
            canonical_json(bad)
    with pytest.raises(ValueError, match="CANONICAL_NON_SAFE_NUMBER"):
        canonical_json({"n": 9007199254740993})

    assert_fail(
        validate_clip({**SHOT3, "transforms": {"n": float("nan")}}),
        "INVALID_SCHEMA",
        "$.transforms.n",
        "not-safe-integer",
    )
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"n": float("inf")}}),
        "INVALID_SCHEMA",
        "$.transforms.n",
        "not-safe-integer",
    )
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"n": 1e16}}),
        "INVALID_SCHEMA",
        "$.transforms.n",
        "not-safe-integer",
    )
    assert_fail(
        validate_clip({**SHOT3, "transforms": {"n": 9007199254740993}}),
        "INVALID_SCHEMA",
        "$.transforms.n",
        "not-safe-integer",
    )

    assert_fail(
        validate_span('{"start":150.0,"end":225}'),
        "INVALID_SCHEMA",
        "$.start",
        "not-safe-integer",
    )
    task = {
        "id": "t",
        "definitionId": "d",
        "version": "1",
        "planRev": 1,
        "dependsOn": [],
        "targets": [],
        "capabilityId": "c",
        "inputs": [],
        "checks": [],
        "effect": "local",
    }
    task_raw = compact(task).replace('"planRev":1', '"planRev":1.0')
    assert_fail(validate_task(task_raw), "INVALID_SCHEMA", "$.planRev", "not-safe-integer")
    command_raw = compact(CONFIRM).replace('"expectedRev":6', '"expectedRev":6.0')
    assert_fail(
        validate_command(command_raw), "INVALID_SCHEMA", "$.expectedRev", "not-safe-integer"
    )
    spec_raw = compact(AD["project"]["spec"]).replace('"sampleRate":48000', '"sampleRate":48000.0')
    assert_fail(
        validate_project_spec(spec_raw), "INVALID_SCHEMA", "$.sampleRate", "not-safe-integer"
    )
    plan_raw = compact(AD["plan"]).replace('"sourceIn":0', '"sourceIn":0.0')
    assert_fail(
        validate_plan(plan_raw), "INVALID_SCHEMA", "$.clips[0].sourceIn", "not-safe-integer"
    )
