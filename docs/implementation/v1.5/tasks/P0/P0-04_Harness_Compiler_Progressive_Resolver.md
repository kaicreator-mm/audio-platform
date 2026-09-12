# P0-04 — Harness Compiler & Progressive Resolver

- **Phase**: P0
- **Status**: DONE (implemented in `packages/audio-harness/src/audio_harness/compiler.py` and
  `packages/audio-harness/src/audio_harness/resolver.py`; tests `tests/test_harness_compiler.py`,
  `tests/test_harness_resolver.py`)
- **Depends on**: P0-02
- **Parallelization**: Wave2

## Goal

将 authoring state 编译成 immutable snapshot，并按上下文渐进加载。

## Deliverables

- dependency resolution
- cycle/reference validation
- tool capability validation
- canonical serialization/content hash
- deterministic metadata filter
- bounded candidate selector

## Tests / Validation

- same content same hash
- dependency cycle
- missing reference
- irrelevant primitive filter
- candidate bound

## Acceptance Criteria

- Compiler framework-neutral
- LLM 只能从合法候选集选择

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- Agent Skills
- OPA bundle pattern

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
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py
- `CANONJSON` — matrix-org/python-canonicaljson @ `086e89950738046b3d4d63fff0b8ae9d1ea1975a` · Apache-2.0 · tests/test_canonicaljson.py; src/canonicaljson/__init__.py

### 2. Contract / Interface
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### 3. Core Implementation
- `CANONJSON` — matrix-org/python-canonicaljson @ `086e89950738046b3d4d63fff0b8ae9d1ea1975a` · Apache-2.0 · tests/test_canonicaljson.py; src/canonicaljson/__init__.py
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### 4. Failure Handling / Edge Cases
- `CANONJSON` — matrix-org/python-canonicaljson @ `086e89950738046b3d4d63fff0b8ae9d1ea1975a` · Apache-2.0 · tests/test_canonicaljson.py; src/canonicaljson/__init__.py
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### 5. Examples / Docs
- `AGENTSKILLS` — agentskills/agentskills @ `69ef37e9424c0a7ea9dd2293b559e43ec8176379` · Apache-2.0 · docs/specification.mdx; skills-ref/src/skills_ref/models.py; skills-ref/src/skills_ref/parser.py

### Task-specific Do / Don't
- Compiler 输出必须 canonical；同内容不同 key 顺序得到同 hash。
- Resolver 先 deterministic filter，再可选 AI selector。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
