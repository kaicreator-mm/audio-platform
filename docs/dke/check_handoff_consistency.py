#!/usr/bin/env python3
"""Fail-closed consistency check for the Audio Platform DKE R5 handoff.

Run from any working directory:
    python docs/dke/check_handoff_consistency.py
This checks documentation pointers and source-scope supersession only; it does
not execute native product tests or grant DKE gate acceptance.
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def load_json(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

def by_id(items: list[dict], key: str) -> dict:
    matches = [item for item in items if item.get("id") == key]
    assert len(matches) == 1, f"expected one {key}, got {len(matches)}"
    return matches[0]

r4 = load_json("DKE_HANDOFF_CANDIDATE_R4.json")
r5 = load_json("DKE_HANDOFF_CANDIDATE_R5.json")
repair = load_json("DKE_HANDOFF_SOURCE_REPAIR_R5.json")
matrix = load_json("BUSINESS_EVIDENCE_MATRIX_R4.json")
packet_r4 = (ROOT / "PREPARATION_REVIEW_PACKET_R4.md").read_text(encoding="utf-8")
packet_r5 = (ROOT / "PREPARATION_REVIEW_PACKET_R5.md").read_text(encoding="utf-8")

r4_a02 = by_id(r4["knowledge_candidates"], "A02")
r4_cq2 = by_id(r4["competency_questions"], "CQ2")
r5_a02 = by_id(r5["knowledge_candidates"], "A02")
r5_cq2 = by_id(r5["competency_questions"], "CQ2")
repair_a02 = by_id(repair["claims"], "A02")
repair_cq2 = by_id(repair["cq_proposals"], "CQ2")

# R4 remains historical; canonical R5 carries the corrected overlay verbatim.
assert r4["schema"] == "devkit/dke-candidate-handoff-r4"
assert "versioned bounded evidential context" in r4_a02["statement"]
assert "versioned bounded evidential context" in r4_cq2["question"]
assert r5["schema"] == "devkit/dke-candidate-handoff-r5"
assert r5["canonical_current"] is True
assert r5["supersedes"]["path"] == "docs/dke/DKE_HANDOFF_CANDIDATE_R4.json"
assert r5["knowledge_candidates"] == repair["claims"]
assert r5["competency_questions"] == repair["cq_proposals"]
assert r5_a02 == repair_a02 and r5_cq2 == repair_cq2
assert "versioned bounded evidential context" not in r5_a02["statement"]
assert "NOT established" in r5_cq2["question"]
assert r5["source_revision"] == r4["source_revision"] == repair["source_revision"]

# Active G4 packet must resolve to R5; R4 may appear only as history.
g4 = packet_r5.split("## G4", 1)[1].split("## G5", 1)[0]
assert "(DKE_HANDOFF_CANDIDATE_R5.json)" in g4
assert "(DKE_HANDOFF_SOURCE_REPAIR_R5.json)" in g4
assert "(DKE_HANDOFF_CANDIDATE_R4.json)" in g4
assert "Historical only" in g4
assert "R4 A02/CQ2" in packet_r5
assert "HISTORICAL / SUPERSEDED" in packet_r4
assert "PREPARATION_REVIEW_PACKET_R5.md" in packet_r4

assert matrix["canonical_candidate_handoff"]["path"] == "docs/dke/DKE_HANDOFF_CANDIDATE_R5.json"
assert matrix["active_reviewer_packet"] == "docs/dke/PREPARATION_REVIEW_PACKET_R5.md"
assert by_id(matrix["rows"], "A02")["obligation"] == r5_a02["statement"]

print("PASS: R4 preserved as history; R5 A02/CQ2, packet pointers and matrix agree.")
print("LIMIT: documentation consistency only; native tests remain NOT_RUN.")
