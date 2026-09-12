from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from eval_harness import EvalProtocol, EvalRun, ManifestEntry, Rating, specs
from eval_harness.exchange import (
    EvalDataError,
    load_manifest,
    load_protocol,
    load_run,
    write_manifest,
    write_run,
)
from eval_harness.runner import DatasetManifest
from media_core import content_hash

ROOT = Path(__file__).resolve().parents[1]


def _manifest() -> DatasetManifest:
    return DatasetManifest(
        name="缅甸语评测",
        version="v1",
        entries=(
            ManifestEntry(
                item_id="i2",
                audio_hash="audio-2",
                storage_ref="s3://bucket/i2.wav",
                annotation_hash="ann-2",
                annotator_set="panel-a",
                split="eval",
                created_at="2026-08-26T00:00:00+00:00",
                licence="internal-eval",
            ),
            ManifestEntry(
                item_id="i1",
                audio_hash="audio-1",
                storage_ref="s3://bucket/i1.wav",
                annotation_hash=None,
                annotator_set=None,
                split="eval",
                created_at="2026-08-26T00:00:00+00:00",
                licence="internal-eval",
            ),
        ),
    )


def test_manifest_exchange_round_trips_utf8_and_writes_sorted_items(tmp_path) -> None:
    path = write_manifest(_manifest(), tmp_path / "manifest.jsonl")

    lines = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0]) == {
        "schema": "apx.dataset-manifest/v1",
        "name": "缅甸语评测",
        "version": "v1",
    }
    assert [json.loads(line)["item_id"] for line in lines[1:]] == ["i1", "i2"]

    loaded = load_manifest(path)
    assert loaded == replace(
        _manifest(), entries=tuple(sorted(_manifest().entries, key=lambda e: e.item_id))
    )
    assert loaded.dataset_hash == _manifest().dataset_hash


def test_protocol_readiness_derives_only_from_strict_loaded_content(tmp_path) -> None:
    ref = "protocol.json"
    content = {"schema": "test-protocol/v1", "scale": {"low": 1, "high": 5}}
    (tmp_path / ref).write_text(json.dumps(content), encoding="utf-8")

    protocol = load_protocol(ref, root=tmp_path)

    assert protocol.ready
    assert protocol.protocol_hash == content_hash(content)
    assert protocol.content is not None
    with pytest.raises(TypeError):
        cast(Any, EvalProtocol)(ref, "0" * 64)


@pytest.mark.parametrize(
    "contents",
    [
        '{"schema":"v1","schema":"v2"}',
        '{"schema":"v1","value":NaN}',
        '["not", "an", "object"]',
    ],
)
def test_protocol_loader_rejects_ambiguous_or_noncanonical_json(tmp_path, contents: str) -> None:
    path = tmp_path / "protocol.json"
    path.write_text(contents, encoding="utf-8")

    with pytest.raises(EvalDataError):
        load_protocol("protocol.json", root=tmp_path)


def test_remote_protocol_reference_cannot_claim_readiness_without_a_fetch_seam() -> None:
    with pytest.raises(EvalDataError, match="remote"):
        load_protocol("https://example.test/protocol.json")


@pytest.mark.parametrize(
    ("contents", "needle"),
    [
        ("", "empty"),
        ('{"schema":"wrong","name":"d","version":"v1"}\n', "schema"),
        ('{"schema":"apx.dataset-manifest/v1","name":"d"}\n', "version"),
        ('{"schema":"apx.dataset-manifest/v1","name":"d","version":"v1"}\n{\n', "line 2"),
    ],
)
def test_manifest_exchange_reports_malformed_input(tmp_path, contents: str, needle: str) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(contents, encoding="utf-8")

    with pytest.raises(EvalDataError, match=needle):
        load_manifest(path)


def test_manifest_exchange_rejects_duplicate_item_ids(tmp_path) -> None:
    path = tmp_path / "duplicate.jsonl"
    manifest = _manifest()
    rows = [
        {"schema": "apx.dataset-manifest/v1", "name": manifest.name, "version": manifest.version},
        {
            "item_id": "i1",
            "audio_hash": "a1",
            "storage_ref": "s3://1",
            "annotation_hash": None,
            "annotator_set": None,
            "split": "eval",
            "created_at": "2026-08-26T00:00:00+00:00",
            "licence": None,
        },
        {
            "item_id": "i1",
            "audio_hash": "a2",
            "storage_ref": "s3://2",
            "annotation_hash": None,
            "annotator_set": None,
            "split": "eval",
            "created_at": "2026-08-26T00:00:00+00:00",
            "licence": None,
        },
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

    with pytest.raises(EvalDataError, match="duplicate"):
        load_manifest(path)


def test_manifest_hash_binds_declared_identity_fields_but_not_created_at() -> None:
    base = _manifest()
    changed = replace(base.entries[0], storage_ref="s3://other/i2.wav")
    assert replace(base, entries=(changed, base.entries[1])).dataset_hash != base.dataset_hash

    changed_time = replace(base.entries[0], created_at="2027-01-01T00:00:00+00:00")
    assert replace(base, entries=(changed_time, base.entries[1])).dataset_hash == base.dataset_hash


def test_run_exchange_round_trips_observations_and_header_identity(tmp_path) -> None:
    manifest = DatasetManifest(
        name="diagnosis",
        version="v1",
        entries=tuple(
            ManifestEntry(f"i{i}", f"hash{i}", f"s3://{i}", created_at="t") for i in range(10)
        ),
    )
    run = EvalRun(
        spec=specs.DIAGNOSIS_USEFULNESS,
        candidate="mix+structure",
        manifest=manifest,
        run_id="run-1",
        ratings=[
            Rating(
                f"i{i}",
                f"r{k}",
                "actionability",
                4,
                comment="好\u2028仍是同一条 JSONL 记录",
                rated_at="t",
            )
            for i in range(10)
            for k in range(3)
        ],
    )

    path = write_run(run, tmp_path / "run.jsonl")
    loaded = load_run(path, spec=run.spec, manifest=manifest)

    assert loaded == run
    assert loaded.run_hash == run.run_hash
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[0]) == {
        "schema": "apx.eval-run/v3",
        "spec_id": run.spec.id,
        "spec_hash": run.spec.spec_hash,
        "candidate": run.candidate,
        "run_id": run.run_id,
        "dataset_hash": manifest.dataset_hash,
    }


def test_run_exchange_rejects_header_identity_mismatch(tmp_path) -> None:
    manifest = DatasetManifest(
        name="diagnosis",
        version="v1",
        entries=tuple(
            ManifestEntry(f"i{i}", f"hash{i}", f"s3://{i}", created_at="t") for i in range(10)
        ),
    )
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest, run_id="r")
    path = write_run(run, tmp_path / "run.jsonl")
    lines = path.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0])
    header["dataset_hash"] = "other"
    path.write_text("\n".join([json.dumps(header), *lines[1:]]) + "\n", encoding="utf-8")

    with pytest.raises(EvalDataError, match="dataset_hash"):
        load_run(path, spec=run.spec, manifest=manifest)


def test_run_exchange_rejects_unknown_record_kind(tmp_path) -> None:
    manifest = DatasetManifest(
        name="diagnosis",
        version="v1",
        entries=(ManifestEntry("i0", "hash", "s3://0", created_at="t"),),
    )
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest, run_id="r")
    path = write_run(run, tmp_path / "run.jsonl")
    lines = path.read_text(encoding="utf-8").splitlines()
    lines.append(json.dumps({"kind": "unknown"}))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with pytest.raises(EvalDataError, match="kind"):
        load_run(path, spec=run.spec, manifest=manifest)


def test_exchange_wraps_invalid_utf8_in_its_error_family(tmp_path) -> None:
    path = tmp_path / "invalid-utf8.jsonl"
    path.write_bytes(b"\xff")

    with pytest.raises(EvalDataError, match="UTF-8"):
        load_manifest(path)


def test_exchange_refuses_to_overwrite_versioned_records(tmp_path) -> None:
    manifest = _manifest()
    manifest_path = write_manifest(manifest, tmp_path / "manifest.jsonl")
    with pytest.raises(EvalDataError, match="overwrite"):
        write_manifest(manifest, manifest_path)

    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest, run_id="r")
    run_path = write_run(run, tmp_path / "run.jsonl")
    with pytest.raises(EvalDataError, match="overwrite"):
        write_run(run, run_path)


def test_raw_product_run_directory_is_private_by_default() -> None:
    result = subprocess.run(
        ["git", "check-ignore", "eval/burmese-music/runs/private-ratings.jsonl"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_run_header_binds_the_exact_spec_definition(tmp_path) -> None:
    manifest = DatasetManifest(
        name="diagnosis",
        version="v1",
        entries=tuple(
            ManifestEntry(f"i{i}", f"hash{i}", f"s3://bucket/{i}", created_at="t")
            for i in range(10)
        ),
    )
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest, run_id="r")
    path = write_run(run, tmp_path / "run.jsonl")
    changed_metric = replace(run.spec.metrics[0], pass_threshold=4.5)
    changed_spec = replace(run.spec, metrics=(changed_metric,))

    assert changed_spec.id == run.spec.id
    assert changed_spec.spec_hash != run.spec.spec_hash
    with pytest.raises(EvalDataError, match="spec_hash"):
        load_run(path, spec=changed_spec, manifest=manifest)


@pytest.mark.parametrize(
    "storage_ref",
    [
        "../outside.wav",
        "file:///tmp/item.wav",
        "https://example.test/item.wav?signature=secret",
        "https://user:secret@example.test/item.wav",
    ],
)
def test_manifest_rejects_non_durable_storage_references(storage_ref: str) -> None:
    with pytest.raises(ValueError, match="storage_ref"):
        ManifestEntry("item", "audio-hash", storage_ref)
