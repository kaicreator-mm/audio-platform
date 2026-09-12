"""Harness replay job support (v1.5 P0-14).

Durable ``harness.replay`` jobs re-execute the frozen rule evaluator under two
pinned snapshots and diff the decisions (see ``audio_harness.replay`` for the
framework-neutral core). This package binds that core to the existing worker
infrastructure WITHOUT introducing a second workflow engine:

* the job row lives in the same PostgreSQL jobs table as every other job and
  is dispatched by ``main._dispatch`` / reconciled by ``recovery`` like
  ``analysis.version`` -- the database remains the durable authority;
* snapshots are read through a READ-ONLY source over the existing
  ``harness_snapshots`` table (schema owned by Alembic migration 0019 via the
  ops API); replay never creates or mutates registry rows or production
  assets, it only writes deterministic report files;
* the handler is idempotent: terminal states short-circuit, and a retry of
  the same payload overwrites the same report file with byte-identical
  content (the report is a pure function of the pins and the case set).
"""

from __future__ import annotations

from .payload import ReplayJobError, ReplayJobRequest, parse_replay_job
from .runner import REPLAY_JOB_KIND, run_harness_replay, write_report
from .snapshots import ReplaySnapshotSource, SnapshotStoreReadOnlyError

__all__ = [
    "REPLAY_JOB_KIND",
    "ReplayJobError",
    "ReplayJobRequest",
    "ReplaySnapshotSource",
    "SnapshotStoreReadOnlyError",
    "parse_replay_job",
    "run_harness_replay",
    "write_report",
]
