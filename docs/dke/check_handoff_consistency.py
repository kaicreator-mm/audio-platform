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


# R9 SC02 additive content/recall consistency (docs-only; not semantic approval).
sc02 = load_json("SC02_CONTENT_RELEVANCE_AUDIT_R6.json")
inventory = load_json("SOURCE_PATH_INVENTORY_R2.json")
shortlist = load_json("SOURCE_RELEVANCE_SHORTLIST_R3.json")
r9 = sc02["r9_single_writer_extension"]
paths_by_name = {row["path"]: row["blob_sha"] for row in inventory["entries"]}
shortlist_paths = {
    row["path"] for group in shortlist["candidate_groups"] for row in group["shortlist"]
}
shortlist_rows = sum(len(group["shortlist"]) for group in shortlist["candidate_groups"])
assert len(inventory["entries"]) == len(paths_by_name) == 776
assert len(shortlist_paths) == 66 and shortlist_rows == 108
assert len(paths_by_name.keys() - shortlist_paths) == 710
assert len(sc02["evidence"]) == 8
assert r9["pre_repair_exact_head"] == "623e0d9d0ded47f5d87c0d8d82c48a121d4d2c22"
assert (
    r9["original_source_revision"]
    == inventory["source_revision"]
    == shortlist["reference_source_revision"]
)
assert r9["path_set_reconciliation"]["r6_shortlisted_unread_unique_paths"] == 58
assert r9["path_set_reconciliation"]["disjoint_read_sample_union_unique_paths"] == 18
omissions = r9["reviewed_omissions"]
assert len(omissions) == len({row["path"] for row in omissions}) == 10
assert (
    sum(row["shortlist_recall_disposition"] == "ACTUAL_HIGH_SIGNAL_OMISSION" for row in omissions)
    == 8
)
assert (
    sum(row["shortlist_recall_disposition"] == "OMITTED_LOW_AUTHORITY_CONTROL" for row in omissions)
    == 2
)
for row in omissions:
    assert row["path"] not in shortlist_paths
    assert row["path"] in paths_by_name and row["blob"] == paths_by_name[row["path"]]
    assert (
        row["read_at_original_revision"] is True
        and row["source_revision"] == inventory["source_revision"]
    )
    assert (
        row["positive"]
        and row["counterexample"]
        and row["source_class"]
        and row["relates_to"]
    )
for path in (
    "adr/0035-audio-capability-provider-boundary.md",
    "packages/audio-production/src/audio_production/planner.py",
    "packages/audio-production/src/audio_production/executor.py",
    "tests/test_audio_capabilities.py",
    "packages/audio-providers/src/audio_providers/pedalboard.py",
    "packages/audio-providers/src/audio_providers/models.py",
):
    assert any(row["path"] == path for row in omissions)
assert len(r9["explicit_counterexamples"]) == 6
assert r9["formal_acceptance"] is False and r9["extraction_ready"] is False
assert r9["native_tests"] == "NOT_RUN" and r9["sap"] == "NOT_QUALIFIED"
g5 = packet_r5.split("## G5", 1)[1].split("## Review/closure decision", 1)[0]
assert "(SC02_CONTENT_RELEVANCE_AUDIT_R6.json)" in g5
assert "NOT_EXHAUSTIVE_RECALL_PASS" in g5
assert "G5=REWORK_PENDING_NEW_EXACT_SHA_INDEPENDENT_REVIEW" in g5
print(
    "PASS: R9 bounded SC02 recall and source-role evidence aligned with R2/R3 and active R5 packet."
)
print(
    "LIMIT: no entire corpus recall, independent reviewer gate, product native "
    "execution, Source Owner or SAP approval."
)
