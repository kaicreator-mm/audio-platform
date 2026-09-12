# Data / Execution / Evidence — v1.6

## Data truth

- SQLite is the standard durable database.
- PostgreSQL is optional for higher-concurrency deployments.
- Media/artifact bytes default to local filesystem; S3-compatible storage is optional.

## Execution truth

```text
create durable job row
-> submit locally or let DB worker discover it
-> atomic claim
-> execute registered handler/capability
-> write progress/result/error to DB
-> stale-running recovery if process is lost
```

No broker is required. Missing background infrastructure cannot erase business truth because there is no separate queue authority.

## Evidence

Harness pins, DecisionPackets, replay/benchmark results and existing Evidence/Eval records remain durable, reviewable records. Optional model/provider output is not promoted to calibrated truth without exact evidence.
