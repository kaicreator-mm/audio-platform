#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("evidence_root")
args = ap.parse_args()
root = Path(args.evidence_root)
required = [
    "LOCAL-00",
    "LOCAL-01",
    "LOCAL-02",
    "LOCAL-03",
    "LOCAL-07",
    "LOCAL-14",
    "LOCAL-15",
    "LOCAL-16",
]
found = {}
for p in root.glob("LOCAL-*.json"):
    try:
        d = json.loads(p.read_text())
        found[d.get("task_id")] = d.get("status")
    except Exception:
        pass
missing = [t for t in required if found.get(t) != "PASS"]
print(
    json.dumps(
        {"evidence_root": str(root), "statuses": found, "required_not_passed": missing}, indent=2
    )
)
raise SystemExit(1 if missing else 0)
