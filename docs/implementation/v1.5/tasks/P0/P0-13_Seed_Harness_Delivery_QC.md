# P0-13 — Seed Harness — Delivery QC

- **Phase**: P0
- **Status**: DONE (implemented in
  `packages/audio-harness/src/audio_harness/seeds/delivery_qc.py` (15 primitives + 9 rules +
  3 delivery profiles: `r128-broadcast`, `streaming-delivery`, `archive-lossless`; profile
  parameters are context variables only, with numeric-literal-purity tests preventing leakage
  into global rules); tests `tests/test_harness_seed_delivery_qc.py` (94))
- **Depends on**: P0-05, P0-06
- **Parallelization**: Wave3，与 Source Inspection 并行

## Goal

建立可配置 delivery profile 的技术 QC Harness。

## Deliverables

- format/channel/sample-rate/peak/loudness/metadata checks
- delivery profile
- validation output
- fixtures

## Tests / Validation

- multiple profiles
- missing profile
- boundary values
- existing QC regression

## Acceptance Criteria

- profile-specific constraint 不变成全局 rule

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
- `PYLOUDNORM` — csteinmetz1/pyloudnorm @ `b8d67bfd3ce5deef872f688fcfa491a0ca69fddd` · MIT · pyloudnorm/meter.py; pyloudnorm/normalize.py; tests/
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 2. Contract / Interface
- `ITU1770` — ITU-R BS.1770-5 @ `BS.1770-5 (11/2023), in force as verified 2026-09-11` · standards/document terms; reference only · Algorithms to measure audio programme loudness and true-peak audio level
- `EBUR128` — EBU R 128 v5.0 @ `Version 5.0, November 2023` · EBU publication terms; reference only · Loudness normalisation and permitted maximum level of audio signals

### 3. Core Implementation
- `PYLOUDNORM` — csteinmetz1/pyloudnorm @ `b8d67bfd3ce5deef872f688fcfa491a0ca69fddd` · MIT · pyloudnorm/meter.py; pyloudnorm/normalize.py; tests/
- `INT` — Current Audio Platform v1.4 source tree @ `project HEAD at task execution time; P0-00 freezes it` · project license · tests/test_codex_harness.py; **/application/library.py; **/application/analysis/run.py

### 4. Failure Handling / Edge Cases
- `PYLOUDNORM` — csteinmetz1/pyloudnorm @ `b8d67bfd3ce5deef872f688fcfa491a0ca69fddd` · MIT · pyloudnorm/meter.py; pyloudnorm/normalize.py; tests/
- `ITU1770` — ITU-R BS.1770-5 @ `BS.1770-5 (11/2023), in force as verified 2026-09-11` · standards/document terms; reference only · Algorithms to measure audio programme loudness and true-peak audio level

### 5. Examples / Docs
- `ITU1770` — ITU-R BS.1770-5 @ `BS.1770-5 (11/2023), in force as verified 2026-09-11` · standards/document terms; reference only · Algorithms to measure audio programme loudness and true-peak audio level
- `EBUR128` — EBU R 128 v5.0 @ `Version 5.0, November 2023` · EBU publication terms; reference only · Loudness normalisation and permitted maximum level of audio signals
- `MUSIC_SKILLS` — bitwize-music-studio/claude-ai-music-skills @ `b1b11a67e8ce5dd07691b68cf736cff8e4c55c87` · CC0-1.0 · reference/SKILL_INDEX.md; skills/mix-engineer/; skills/mastering-engineer/

### Task-specific Do / Don't
- BS.1770-5 是 measurement algorithm authority；R128 是 profile 之一。
- 禁止从 MUSIC_SKILLS 的固定 -14 LUFS 文案推导全局规则。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
