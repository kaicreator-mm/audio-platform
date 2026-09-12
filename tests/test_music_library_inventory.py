from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

_SCRIPT = Path(__file__).parents[1] / "scripts" / "inventory_music_library.py"
_SPEC = importlib.util.spec_from_file_location("inventory_music_library", _SCRIPT)
assert _SPEC and _SPEC.loader
_MODULE = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _MODULE
_SPEC.loader.exec_module(_MODULE)
SCHEMA = _MODULE.SCHEMA
build_inventory = _MODULE.build_inventory
verify_inventory = _MODULE.verify_inventory


def test_inventory_is_read_only_deterministic_and_hash_bound(tmp_path: Path) -> None:
    root = tmp_path / "MM"
    root.mkdir()
    (root / "song.mp3").write_bytes(b"audio-one")
    (root / "notes.txt").write_text("ignore", encoding="utf-8")
    nested = root / "sub"
    nested.mkdir()
    (nested / "song.wav").write_bytes(b"audio-two")

    first = build_inventory(root)
    second = build_inventory(root)

    assert first == second
    assert first["schema"] == SCHEMA
    assert first["item_count"] == 2
    assert [item["relative_path"] for item in first["items"]] == ["song.mp3", "sub/song.wav"]
    assert len(first["inventory_sha256"]) == 64
    assert not (root / "inventory.json").exists()


def test_inventory_limit_is_sorted_and_output_shape_is_json_safe(tmp_path: Path) -> None:
    root = tmp_path / "MM"
    root.mkdir()
    (root / "b.mp3").write_bytes(b"b")
    (root / "a.mp3").write_bytes(b"a")

    inventory = build_inventory(root, limit=1)

    assert inventory["item_count"] == 1
    assert inventory["items"][0]["relative_path"] == "a.mp3"
    json.dumps(inventory, ensure_ascii=False)


def test_inventory_verification_detects_content_changes(tmp_path: Path) -> None:
    root = tmp_path / "MM"
    root.mkdir()
    song = root / "song.mp3"
    song.write_bytes(b"before")
    inventory = build_inventory(root)

    result = verify_inventory(inventory, root)
    assert result["status"] == "complete"
    assert result["checked_items"] == 1

    song.write_bytes(b"after")
    try:
        verify_inventory(inventory, root)
    except ValueError as exc:
        assert "content changed" in str(exc)
    else:
        raise AssertionError("changed content must fail inventory verification")
