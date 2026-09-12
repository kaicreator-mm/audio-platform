"""Generate the deterministic non-human-gated ops API OpenAPI snapshot."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings


def generate() -> dict[str, object]:
    settings = Settings(
        database_url="sqlite://", data_dir=Path("runtime/openapi"), music_root=Path("D:/Music/MM")
    )
    container = build_test_container(settings)
    return build_app(container.settings, container).openapi()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("apps/ops-api/openapi.json"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Repository truth is LF (tests/test_line_endings.py); pin the newline so
    # the snapshot is byte-identical regardless of the generating platform.
    args.output.write_text(
        json.dumps(generate(), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
