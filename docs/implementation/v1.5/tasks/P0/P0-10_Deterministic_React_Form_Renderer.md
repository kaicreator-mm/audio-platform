# P0-10 — Deterministic React Form Renderer

- **Phase**: P0
- **Status**: DONE (implemented in `apps/ops-web/src/features/harness/`:
  `formspec.ts` typed payload mirror + issue grouping + visibility helper,
  `FormWidgets.tsx` leaf widgets, `widgetRegistry.tsx` allowlist registry,
  `FormRenderer.tsx` deterministic form renderer, `usePlannedFormValues.ts`
  recommended-value answer set, `harness-form.css` scoped styles; tests in
  `formspec.test.ts` + `FormRenderer.test.tsx`. No new npm dependency.)
- **Depends on**: P0-07
- **Parallelization**: Wave3

## Goal

实现白名单 FormSpec 前端运行时。

## Deliverables

- single/multi select
- toggle/number/range/tag
- asset/version/reference pickers
- comparison/decision table
- explanation/risk
- conditional visibility

## Tests / Validation

- unknown component safe failure
- validation UX
- keyboard/accessibility smoke
- malicious content

## Acceptance Criteria

- 不执行 FormSpec 中的 HTML/JS
- 前端不维护权威业务规则

## Do Not

- 不修改本 Task 范围外功能。

## L2 References

- `00_L2_ARCHITECTURE_EVIDENCE.md` 与当前源码。

## Notes

- Renderer consumes plain `apx.harness.formspec/v1` / `PlannedForm` / `Issue`
  JSON payloads (P0-07 contract of truth) until P0-09 ships the generated API.
- Unknown widget renders an explicit safe-failure state (`role="alert"`),
  never a fallback; option widgets without options fail the same way.
- `presentation` is inert: renderer-owned allowlist (`placeholder`, `unit`,
  `max_choices`) plus escaped-text display of every other key; values never
  become event handlers or URL attributes; no `dangerouslySetInnerHTML`.
- Conditional visibility uses inert `show_when_field`/`show_when_value`
  presentation scalars as DISPLAY logic only; hidden fields keep their
  recommended value so the server still validates the full answer set.
- The UI runs no validity checks of its own: server-returned `Issue`s are
  grouped by JSON path (`$.field`, `$.field[i]`) and displayed per field;
  issues of hidden fields and unknown paths surface at form level (never
  dropped). Submit uses `noValidate` — the server is the only validator.
- Same payload renders to the same DOM (determinism is tested).
- Reference-use (RJSF @ 033a53f, Apache-2.0, read-only): borrowed the
  registry/widgets layering and the flat-error-list -> per-field error group
  idea; NOT borrowed: JSON-Schema-driven form generation, uiSchema, themes,
  and no rjsf dependency was added.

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
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 2. Contract / Interface
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 3. Core Implementation
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 4. Failure Handling / Edge Cases
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### 5. Examples / Docs
- `RJSF` — rjsf-team/react-jsonschema-form @ `033a53f57e86b31af22e9361e6574eb646eaca03` · Apache-2.0 · packages/utils/src/types.ts; packages/validator-ata/test/validator.test.ts; packages/docs/docs/api-reference/utility-functions.md

### Task-specific Do / Don't
- 借鉴 registry/templates/widgets 分层，但保持项目自己的 UI design system。
- unknown component 必须 render safe error，不 fallback 到 dangerouslySetInnerHTML。

### Reference-use report required

完成任务时额外报告：实际读取的 repo/path/commit、借鉴点、未借鉴点、License 判断、是否新增依赖。

完整 Reference 元数据见 `07_L3_REFERENCE_CATALOG.md`。
