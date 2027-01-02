# Execution Contract — MSR3-B06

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
base_sha: "aca834394a06714a00f13522a580e69a5570d62f"
branch: "task/mixstudio-r3-B06"
agent_freedom: "F1_BOUNDED_IMPLEMENTATION"
public_contracts_fixed:
  - "真实小片提取字幕或随片字幕、修订再合成，缺目标不执行，源文件摘要不变"
invariants:
  - "lint"
  - "typecheck"
  - "test:task B06"
  - "HANDOFF.md applicable gates"
write_set:
  - "mixstudio/workers/restudio/"
  - "mixstudio/tests/B06/"
forbidden:
  - "upstream repositories"
  - "historical acceptance evidence"
  - "outside write set"
task_learning_closeout: "TASK_LEARNING=NONE_MATERIAL unless a material reusable defect is found; then use a durable exact-SHA reference"
completion_rule: "Focused and required gates PASS on the exact candidate; push branch, create PR to version/mixstudio-r3, obtain independent exact-SHA Review PASS before merge."
blocker_rule: "Publish FAIL/BLOCKED with command, exit code, evidence and downstream scope; do not weaken acceptance or self-approve."
```

Implementation order: Tests → Contract → Core → Failure Handling → L3.
