# Execution Contract — MSR3-B05

> Subordinate to the Task Pack and Frozen Authority; no scope or gate expansion is granted.

```yaml
task_pack_ref: "https://github.com/kaicreator-mm/audio-platform/blob/f96a607f3a31aaacf52c0cefb3df8a34b457167f/docs/implementation/mixstudio-r3/TASKS.md"
authority_refs:
  - "docs/implementation/mixstudio-r3/PRD-L1.md"
  - "docs/implementation/mixstudio-r3/L2.md"
  - "docs/implementation/mixstudio-r3/L3.md"
  - "docs/implementation/mixstudio-r3/HANDOFF.md"
implementation_profile_refs: []
project_overrides_ref: "docs/implementation/mixstudio-r3/.dev-standard/PROJECT_OVERRIDES.md"
base_sha: "7d89660792a9f6d4a2a9f97bfac6cbdfc09ed5cc"
branch: "task/mixstudio-r3-B05"
agent_freedom: "F1_BOUNDED_IMPLEMENTATION"
public_contracts_fixed:
  - "真实 WAV 处理，非削波样本 -6 dB 误差≤0.2 dB，拒绝越界路径与未知能力"
invariants:
  - "lint"
  - "typecheck"
  - "test:task B05"
  - "HANDOFF.md applicable gates"
write_set:
  - "mixstudio/workers/audio/"
  - "mixstudio/packages/io/"
  - "mixstudio/tests/B05/"
forbidden:
  - "upstream repositories"
  - "historical acceptance evidence"
  - "outside write set"
task_learning_closeout: "TASK_LEARNING=NONE_MATERIAL unless a material reusable defect is found; then use a durable exact-SHA reference"
completion_rule: "Focused and required gates PASS on the exact candidate; push branch, create PR to version/mixstudio-r3, obtain independent exact-SHA Review PASS before merge."
blocker_rule: "Publish FAIL/BLOCKED with command, exit code, evidence and downstream scope; do not weaken acceptance or self-approve."
```

Implementation order: Tests → Contract → Core → Failure Handling → L3.
