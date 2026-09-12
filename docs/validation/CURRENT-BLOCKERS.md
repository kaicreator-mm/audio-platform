# Current Blockers

## B0 — Source integrity

`adapters.runtime` 被 working tree 删除但仍被 import。

Status: RESOLVED by P0-00 (2026-09-11)。文件已恢复，并由
`tests/test_v15_task_guard.py::test_shared_runtime_package_stays_present` 守护。

## B1 — Agent documentation invariant

root `CLAUDE.md` 与 `test_codex_harness` 的“不得存在 CLAUDE.md”断言冲突。

Status: RESOLVED by P0-01 (2026-09-11)。过时断言已被
`test_root_claude_md_is_a_thin_delegate_entrypoint`（thin delegate entrypoint policy）取代。

## B2 — Full validation environment

本次执行环境离线且没有 Playwright wheel，无法重新运行完整 `uv run pytest`。

Status: superseded (2026-09-11)。uv 环境下的完整验收记录见
`docs/implementation/v1.5/BASELINE.md` 第 4 节；Playwright chromium 已安装后
e2e gate 正常运行。

## B3 — Human/eval evidence

真实 Burmese/native-speaker/provider/rights evidence 仍由
`../exec-plans/active/0001-phase0-real-evals.md` 管理。

Status: external/human gated.

## B4 — v1.5 implementation

P0 Domain Harness Foundation 已完成；P1–P3 仍未完成。Cairn / dx-service 属于 P2，
真实 AI Runtime production integration 属于后续 planner/executor 使用阶段；当前只有 P0 Port + fake adapter。

Status: P0 CLOSED；下一执行阶段为 P1-01。具体状态以 `../implementation/v1.5/STATUS.md` 为准。
