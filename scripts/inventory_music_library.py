"""Build a deterministic, read-only inventory of the authorized music root.

This produces preparation data for HUMAN-01 and HUMAN-PILOT-01.  It does not
claim ownership, consent, quality, or pilot authorization, and it never edits
the source directory.  The inventory hash covers only the sorted item records
so the same library bytes and relative paths produce the same identity.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA = "audio-platform.music-library-inventory/v1"
DEFAULT_ROOT = Path("D:/Music/MM")
DEFAULT_OUTPUT = Path("runtime/music-library-inventory.json")
AUDIO_EXTENSIONS = frozenset({".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav", ".wma"})


def _sha256(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _inventory_hash(items: Sequence[Mapping[str, Any]]) -> str:
    canonical = "\n".join(json.dumps(item, sort_keys=True, separators=(",", ":")) for item in items)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_inventory(root: Path, *, limit: int | None = None) -> dict[str, Any]:
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"music root is not a directory: {root}")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")

    items: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().casefold()):
        if not path.is_file() or path.is_symlink() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        relative_path = path.relative_to(root).as_posix()
        content_hash, size_bytes = _sha256(path)
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        items.append(
            {
                "item_id": hashlib.sha256(relative_path.encode("utf-8")).hexdigest()[:32],
                "relative_path": relative_path,
                "size_bytes": size_bytes,
                "content_hash": content_hash,
                "media_type": media_type,
            }
        )
        if limit is not None and len(items) >= limit:
            break

    return {
        "schema": SCHEMA,
        "root": str(root),
        "item_count": len(items),
        "inventory_sha256": _inventory_hash(items),
        "items": items,
    }


def verify_inventory(document: Mapping[str, Any], root: Path) -> dict[str, Any]:
    """Verify an inventory's hashes and paths without changing the source tree."""

    if document.get("schema") != SCHEMA:
        raise ValueError(f"unsupported inventory schema: {document.get('schema')!r}")
    root = root.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"music root is not a directory: {root}")
    if document.get("root") != str(root):
        raise ValueError("inventory root does not match the verification root")
    raw_items = document.get("items")
    if not isinstance(raw_items, list) or not all(isinstance(item, dict) for item in raw_items):
        raise ValueError("inventory items must be a list of objects")
    items = [item for item in raw_items if isinstance(item, dict)]
    if document.get("item_count") != len(items):
        raise ValueError("inventory item_count does not match items")
    if document.get("inventory_sha256") != _inventory_hash(items):
        raise ValueError("inventory_sha256 does not match item records")

    seen_paths: set[str] = set()
    seen_ids: set[str] = set()
    for item in items:
        relative = item.get("relative_path")
        item_id = item.get("item_id")
        expected_hash = item.get("content_hash")
        expected_size = item.get("size_bytes")
        if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
            raise ValueError("inventory contains an invalid relative_path")
        if relative in seen_paths or not isinstance(item_id, str) or item_id in seen_ids:
            raise ValueError("inventory contains duplicate path or item_id")
        if item_id != hashlib.sha256(relative.encode("utf-8")).hexdigest()[:32]:
            raise ValueError(f"inventory item_id does not match relative_path: {relative}")
        if not isinstance(expected_hash, str) or not isinstance(expected_size, int):
            raise ValueError(f"inventory record is incomplete: {relative}")
        candidate = (root / Path(relative)).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise ValueError(f"inventory path escapes root: {relative}") from exc
        if not candidate.is_file() or candidate.is_symlink():
            raise ValueError(f"inventory file is missing or symlinked: {relative}")
        actual_hash, actual_size = _sha256(candidate)
        if actual_hash != expected_hash or actual_size != expected_size:
            raise ValueError(f"inventory content changed: {relative}")
        seen_paths.add(relative)
        seen_ids.add(item_id)
    return {
        "status": "complete",
        "root": str(root),
        "checked_items": len(items),
        "inventory_sha256": document["inventory_sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--limit", type=int, help="inventory at most this many sorted files")
    parser.add_argument("--verify", type=Path, help="verify an existing inventory JSON")
    args = parser.parse_args()
    try:
        if args.verify is not None:
            document = json.loads(args.verify.read_text(encoding="utf-8"))
            result = verify_inventory(document, args.root)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        inventory = build_inventory(args.root, limit=args.limit)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(inventory, ensure_ascii=False, indent=2) + os.linesep,
            encoding="utf-8",
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "status": "complete",
                "output": str(args.output.resolve()),
                "item_count": inventory["item_count"],
                "inventory_sha256": inventory["inventory_sha256"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
