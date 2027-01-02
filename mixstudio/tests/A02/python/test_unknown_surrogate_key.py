"""Unknown lone-surrogate object keys must fail closed as unknown-field, not UnicodeEncodeError."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mixstudio_ports import validate_command_submission, validate_raw_json, validate_span

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
AD = json.loads((FIXTURES_DIR / "ad-umbrella-12s.json").read_text(encoding="utf-8"))
CONFIRM_ITEM = next(item for item in AD["commands"] if item["command"]["type"] == "Confirm")
LONE = "\ud800"
LONE_PATH = '$["\\ud800"]'


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def assert_unknown_field(verdict: dict[str, Any], path: str) -> None:
    assert verdict["ok"] is False, verdict
    first = verdict["errors"][0]
    assert first == {"code": "INVALID_SCHEMA", "path": path, "detail": "unknown-field"}, verdict


def test_object_validation_reports_unknown_lone_surrogate_keys() -> None:
    assert_unknown_field(validate_span({"start": 0, "end": 1, LONE: 1}), LONE_PATH)
    assert_unknown_field(validate_span({"start": 0, "end": 1, LONE: 1, "a": 2}), "$.a")


def test_raw_json_validation_reports_unknown_lone_surrogate_keys() -> None:
    raw = '{"start":0,"end":1,"\\ud800":1}'
    assert_unknown_field(validate_span(raw), LONE_PATH)
    assert_unknown_field(validate_raw_json("Span", raw), LONE_PATH)


def test_command_submission_reports_unknown_lone_surrogate_keys() -> None:
    command = CONFIRM_ITEM["command"]
    context = CONFIRM_ITEM["context"]
    raw_command = compact(command)[:-1] + ',"\\ud800":1}'
    assert_unknown_field(
        validate_command_submission({**command, LONE: 1}, context),
        LONE_PATH,
    )
    assert_unknown_field(validate_command_submission(raw_command, context), LONE_PATH)
    assert_unknown_field(
        validate_command_submission(command, {**context, LONE: 1}),
        f"$.context{LONE_PATH[1:]}",
    )
