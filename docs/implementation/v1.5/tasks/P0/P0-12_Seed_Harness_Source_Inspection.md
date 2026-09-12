# P0-12 — Seed Harness — Source Inspection

- **Phase**: P0
- **Status**: DONE (implemented in
  `packages/audio-harness/src/audio_harness/seeds/source_inspection.py` (11 primitives + 4 rules +
  FormSpec, build/compile/register three-stage wiring); hard rules traceable to EBU R128 /
  ITU BS.1770-5 with engineering defaults explicitly downgraded and annotated; tests
  `tests/test_harness_seed_source_inspection.py` (47))
- **Depends on**: P0-05, P0-06
- **Parallelization**: Wave3，与 Delivery QC 并行

## Goal

建立第一个高确定性、可 replay 的专业 Harness。

## Deliverables

- source inspection workflow
- clipping/noise/silence/phase/headroom/format checks
- decision models
- constraints
- validations
- fixtures

## Tests / Validation

- normal/edge/counterexample
- missing measurement
- false positive guard

## Acceptance Criteria

- 复用现有 Analysis
- 不 invent 艺术阈值
- 每条知识类型明确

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
- `LIBROSA` — librosa/librosa @ `f808bac0812469049fd8167c87f45813b7d57b32` · ISC · librosa/feature/; librosa/onset.py; librosa/beat.py
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### 2. Contract / Interface
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 3. Core Implementation
- `LIBROSA` — librosa/librosa @ `f808bac0812469049fd8167c87f45813b7d57b32` · ISC · librosa/feature/; librosa/onset.py; librosa/beat.py
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/
- `LIBROSA` — librosa/librosa @ `f808bac0812469049fd8167c87f45813b7d57b32` · ISC · librosa/feature/; librosa/onset.py; librosa/beat.py

### 5. Examples / Docs
- `REAPER_MCP` — mthines/reaper-mcp @ `4a01d1efe7b3b165e2354153445d515a101caf46` · MIT · README.md; CLAUDE.md; knowledge/plugins/

### Task-specific Do / Don't
- Analysis measurement 与 Decision Model 分开。
- source inspection 尽量复用现有 analyzer；Harness 不重新做 DSP。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
