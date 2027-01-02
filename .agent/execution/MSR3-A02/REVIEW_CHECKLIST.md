# Review Checklist — MSR3-A02

- Verify current PR HEAD/base and all evidence bind the same exact SHA/tree.
- Rebuild context from GitHub, the fixed Task Pack and pinned ADS; do not rely on Builder narration.
- Verify acceptance, red-first evidence, write set, no forbidden edits and no weakened tests.
- Exercise the failure matrix, real SDK/DE/provider/media paths applicable to this task and explicit NOT_RUN/BLOCKED items.
- Verify Execution Pack `base_sha` and dependency completion were current at Claim and any later drift is classified fail-closed.
- Verify `TASK_LEARNING=NONE_MATERIAL` or a durable exact-subject material-learning reference.
- HEAD change invalidates prior Review PASS; result is PASS/FAIL with P0–P3 findings and What was NOT proven.
