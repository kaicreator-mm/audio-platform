# P0-01 — v1.4.1 Release & Documentation Closure

- **Phase**: P0
- **Status**: TODO
- **Depends on**: P0-00
- **Parallelization**: 可与 contract 准备并行，但应在 P0 Gate 前完成

## Goal

清理已知 release/document blocker。

## Deliverables

- 修复 CLAUDE.md/Codex harness 冲突
- 整理 active/completed/superseded docs
- 修正 README/ARCHITECTURE 旧 Temporal/multi-tenant/public API 残留
- 建立 clean source package 规则
- 处理 line-ending policy

## Tests / Validation

- test_codex_harness
- source package smoke
- git diff/line-ending sanity

## Acceptance Criteria

- 源码审核包不包含 .env/.venv/node_modules/runtime/.git
- 权威文档路径唯一

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- `00_L2_ARCHITECTURE_EVIDENCE.md` 与当前源码。

## Notes

- 无。

## Completion Report Required

执行完成后必须报告：

1. 修改文件清单；
2. 新增/修改的 contract；
3. focused test 结果；
4. architecture invariant 结果；
5. 未运行测试及原因；
6. 遗留风险；
7. 是否需要修正后续 Task 定义；
8. 不得自行开始下一个 Task。

## L3 Task-level Reference Pack

> 阅读顺序：Tests → Contract/Interface → Core Implementation → Failure Handling → Examples/Docs。只读本任务最小参考集。

### 1. Tests first
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 5. Examples / Docs
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### Task-specific Do / Don't
- AgentSkills 同时保留 AGENTS.md/CLAUDE.md 的方式只作 agent-doc 结构参考；本项目仍以现有 harness 测试为最终约束。
- 源码包使用 allowlist/git-archive 思路，不做 denylist 漏洞式清理。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。

## Current source snapshot blocker — 2026-09-11

The uploaded source snapshot is based on `master` / `0a70f20fa7546f1e40e9c719fc3bdff1cc7a3e98`,
but its working tree deletes:

- `packages/adapters/src/adapters/runtime/__init__.py`
- `packages/adapters/src/adapters/runtime/health.py`
- `packages/adapters/src/adapters/runtime/settings.py`

while current `ops-api`, `worker`, and tests still import `adapters.runtime`.

This is a **real semantic blocker**, not line-ending noise. Before v1.5 implementation proceeds, either:

1. restore the shared runtime package from the v1.4 baseline; or
2. replace it with an explicitly reviewed equivalent contract and update all imports/tests atomically.

Do not paper over this with PYTHONPATH, installed stale packages, or test skips.
