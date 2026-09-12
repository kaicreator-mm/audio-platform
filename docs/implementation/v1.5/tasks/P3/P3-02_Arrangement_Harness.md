# P3-02 — Arrangement Harness

- **Phase**: P3
- **Status**: TODO
- **Depends on**: P3-01
- **Parallelization**: 与 P3-03/P3-04 并行

## Goal

建立 Arrangement Pattern 第一版。

## Deliverables

- section contrast
- density/register/stereo/rhythm patterns
- alternatives/tradeoffs
- validation

## Tests / Validation

- multiple valid alternatives
- minimal arrangement exception
- genre convention conflict

## Acceptance Criteria

- 输出候选，不输出唯一正确答案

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
- `MUSIC_SKILLS` — bitwize-music-studio/claude-ai-music-skills @ `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87` · CC0-1.0 · reference/SKILL_INDEX.md; skills/mix-engineer/; skills/mastering-engineer/
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `MUSIC_SKILLS` — bitwize-music-studio/claude-ai-music-skills @ `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87` · CC0-1.0 · reference/SKILL_INDEX.md; skills/mix-engineer/; skills/mastering-engineer/

### 4. Failure Handling / Edge Cases
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 5. Examples / Docs
- `MUSIC_SKILLS` — bitwize-music-studio/claude-ai-music-skills @ `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87` · CC0-1.0 · reference/SKILL_INDEX.md; skills/mix-engineer/; skills/mastering-engineer/

### Task-specific Do / Don't
- Arrangement 输出多个策略和 tradeoff；包括 minimal arrangement 反例。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
