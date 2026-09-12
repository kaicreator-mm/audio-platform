# Audio Platform v1.6.0 — Local Completion Task Pack v2

This pack completes the evidence that cannot be established reliably in the offline ChatGPT
execution environment. It is designed to be executed against the **v1.6.0 Local Development
Baseline**.

## Rule

1. Finish LOCAL-00 through LOCAL-16 in DAG order.
2. Do not change the product into PostgreSQL/S3/GPU-first. SQLite + local files remain the default.
3. Optional providers must fail closed. Never silently substitute algorithms.
4. Model weights must be pinned by source/version/hash/license.
5. GPL/AGPL-gated providers require an explicit project decision before default/bundled enablement.
6. Do not inspect or run the Hidden Validation Pack until all implementation/local tasks are complete.
7. At closeout, run Hidden Validation and attach its report without modifying tests to make them pass.

## Completion definition

A task is DONE only when its acceptance gates pass and evidence is written to:
`runtime/v1.6-local-evidence/<run-id>/`.

See `TASK_DAG.md`, `TASK_REGISTRY.json`, and individual task files.
