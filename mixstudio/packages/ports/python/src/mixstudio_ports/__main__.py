"""Batch CLI used by the TypeScript<->Python contract parity checks."""

from __future__ import annotations

import json
import sys
from typing import Any

from . import schema_v1 as schema


def _dispatch(fn_name: str, case: dict[str, Any]) -> Any:
    value = case.get("input")
    if fn_name == "validateSpan":
        return schema.validate_span(value)
    if fn_name == "validateRef":
        return schema.validate_ref(value)
    if fn_name == "validateClip":
        return schema.validate_clip(value)
    if fn_name == "validateLink":
        return schema.validate_link(value)
    if fn_name == "validateTask":
        return schema.validate_task(value)
    if fn_name == "validatePlan":
        return schema.validate_plan(value)
    if fn_name == "validateProjectSpec":
        return schema.validate_project_spec(value)
    if fn_name == "validateProjectProjection":
        return schema.validate_project_projection(value)
    if fn_name == "validateCommandResult":
        return schema.validate_command_result(value)
    if fn_name == "validateCommand":
        return schema.validate_command(value)
    if fn_name == "validateEvent":
        return schema.validate_event(value)
    if fn_name == "validateProposal":
        return schema.validate_proposal(value)
    if fn_name == "validateIpcRequest":
        return schema.validate_ipc_request(value)
    if fn_name == "validateIpcResponse":
        return schema.validate_ipc_response(value)
    if fn_name == "validateSseFrame":
        return schema.validate_sse_frame(value)
    if fn_name == "validateCommandSubmission":
        return schema.validate_command_submission(value, case.get("context"))
    if fn_name == "validateEventForCommand":
        return schema.validate_event_for_command(value["command"], value["event"])
    if fn_name == "validateChatRequest":
        return schema.validate_chat_request(value, case.get("context"))
    if fn_name == "parseContractJson":
        return schema.parse_contract_json(value)
    if fn_name == "validateRawJson":
        return schema.validate_raw_json(value["typeName"], value["text"])
    if fn_name == "computeTimebase":
        return schema.compute_timebase(value["fps"], value["sampleRate"])
    if fn_name == "frameRangeToSpan":
        return schema.frame_range_to_span(
            value["startFrame"], value["endFrame"], value["fps"], value["sampleRate"]
        )
    if fn_name == "computeInputHash":
        return schema.compute_input_hash(value)
    if fn_name == "computePlanDigest":
        return schema.compute_plan_digest(value)
    if fn_name == "canonicalJson":
        return schema.canonical_json(value)
    if fn_name == "decideIdempotency":
        return schema.decide_idempotency(value.get("existingInputHash"), value["command"])
    raise ValueError(f"UNKNOWN_FN {fn_name}")


def _to_verdict(result: Any) -> dict[str, Any]:
    if isinstance(result, dict) and isinstance(result.get("ok"), bool):
        return result
    return {"ok": True, "value": result}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    payload = json.load(sys.stdin)
    results = []
    for case in payload["cases"]:
        results.append(
            {
                "id": case["id"],
                "verdict": _to_verdict(_dispatch(case["fn"], case)),
            }
        )
    sys.stdout.write(json.dumps({"results": results}, ensure_ascii=False, separators=(",", ":")))
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
