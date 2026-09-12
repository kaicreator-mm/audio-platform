"""Fail when the checked-in OpenAPI snapshot differs from the app factory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from generate_ops_openapi import generate


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, default=Path("apps/ops-api/openapi.json"))
    args = parser.parse_args()
    if not args.snapshot.is_file():
        print("openapi snapshot is missing")
        return 1
    expected = json.loads(args.snapshot.read_text(encoding="utf-8"))
    actual = generate()
    if actual != expected:
        print("openapi snapshot drift detected")
        return 1
    print("openapi snapshot is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
