# @mixstudio/knowledge — MixStudio R3 领域知识包（MSR3-B04）

确定性、可追溯、失败关闭的领域知识：广告 / 纯音频 / 改编模板、价签 / 字幕 / 含价旁白 / 响度 / 图层规则、
能力登记、按工程选区权限与预算的数据选择、价格事实传播与锁语义，以及仅显式审核后可检索复用的经验。
所有公开类型与函数由 `src/index.ts` 导出；依赖仅 `@mixstudio/ports`（A02 契约）。

## 来源与版本

- 冻结权威：`docs/implementation/mixstudio-r3/L3.md#4-领域规则和制作`，规划修订 `f96a607f3a31aaacf52c0cefb3df8a34b457167f`，
  L3 文档 sha256 见 `L3_SHA256` 与 `AUTHORITY_DOCS`；每条规则、模板、能力、配方带 `source`（document/section/anchor/
  revision/sha256/verified/requirements）与内容摘要 `digest`，`compute*Digest` 可按内容重算。
- L3 未给出的数值启发式（响度目标/容差、峰值上限、铺底目标、安全区比例、固定行数）**不标成 L3 已核实事实**：
  它们仅在 `LOCAL_CANDIDATE_THRESHOLDS` 中登记为 `provenance: 'local-candidate'`、`verified: false`。响度校验需显式
  `loudnessTarget` / `peakCeilingDbfs` / 铺底 `targetGainDb`+`toleranceDb`，未提供时返回 `unknown`；响度规则需显式
  `loudnessPolicy`，否则返回 `requires-review` + `evidence.thresholdProvenance: 'local-candidate'`、`verified: false`。
  安全区比例与固定 2 行限制已移除：图层/价签按画幅 `0..width/height` 校验，字幕可容纳行数按画幅高度与行高几何推导。
- 未核实配方（`status: 'draft'` / `verification: null`）不能激活；配方只引用版本化动作（规则 / 能力 / 检查项），
  核实记录绑定配方摘要，任何步骤/标题改动都会触发 `RECIPE_TAMPERED`。`retired` 配方不能核实/激活；未知
  `definitionId` 不能核实/激活（`UNKNOWN_TEMPLATE`）；模板不允许的能力步骤在定义/核实/激活时被拒绝
  （`CAPABILITY_NOT_ALLOWED`）。

## 模板（`TEMPLATES` / `getTemplate` / `listTemplates` / `validateTemplateInput` / `validatePlanForTemplate`）

每个模板保存 `definitionId`、`version`、`fields`、`requiredData`、`allowedCapabilities`、`checks`：

| definitionId | version | mode | 要点 |
|---|---|---|---|
| `mixstudio.template.ad` | `1.0.0` | `audio-visual` | 商品名/售价事实、价签、含价旁白、音乐/环境声、合成与一致性检查 |
| `mixstudio.template.audio-only` | `1.0.0` | `audio` | 规格、至少一条音频源；**不含 `audio.tts`**（手工/导入无需模型） |
| `mixstudio.template.adaptation` | `1.0.0` | `audio-visual` | 来源媒体（源摘要不变）、目标规格、字幕语言/文案；`preserve.originalAudio=false` 被拒绝（`ORIGINAL_AUDIO_REQUIRED`） |

`validateTemplateInput` 对缺失资料返回显式 `MissingDataHint`（`code` / `field` / `kind` / `message` / `recovery`），
不填充默认值；事实与规格通过 A02 契约校验（`PriceFactValue`、`FactValue`、`ProjectSpec`、`Ref`），产生
`INVALID_FACT` / `INVALID_RESOURCE` / `INVALID_SPEC` / `MODE_MISMATCH`。不可信输入（如 `input = null`）返回 typed
`INVALID_SCHEMA` 而不是抛异常。`validatePlanForTemplate` 对 `null` 计划、缺失 `checks`、`null` 任务返回 typed
`INVALID_SCHEMA`；对未知能力（`UNKNOWN_CAPABILITY`）、未核实能力（`CAPABILITY_UNVERIFIED`）、模板不允许能力
（`CAPABILITY_NOT_ALLOWED`）、效果不符（`CAPABILITY_EFFECT_MISMATCH`）与未知/未登记检查项（`UNKNOWN_CHECK`）失败关闭。

## 规则（`RULES` / `getRule` / `evaluateRule` / `runRuleValidator` / `aggregateValidations`）

| rule id/version | 适用条件 | 读写 | 决策与替代项 | 验证器 |
|---|---|---|---|---|
| `price-tag@1.0.0` | audio-visual + 价签目标（`price-consistent-with-fact` 或 `product.price` 链接；按链接区间与选区相交过滤） | 读 `product.price` 等；写 `transforms.priceText/priceCurrency/priceMinorUnits/layout` | currency+minorUnits 确定性排版，按画幅边界布局；烘焙文字 → `manual-mask` / `partial-regenerate`；锁 → 冲突 | `price-tag-text` |
| `subtitle@1.0.0` | audio-visual + 字幕片段（约束/链接/`subtitleText`/含 `{{product.price}}` 事实；空 constraints/links 也识别） | 读 `product.price`、`subtitle.text`；写 `transforms.subtitleText/subtitleLayout` | 画幅几何断行（不强制固定行数/安全区）；`{{product.price}}` 替换；越界 → `split-lines` / `reduce-font`；烘焙文字 → 遮罩/重制 | `subtitle-in-frame` |
| `price-narration@1.0.0` | 含价旁白片段（`price-spoken-matches-fact`） | 读 `product.price`、`product.name`、`narration.template`；写 `transforms.script/priceText/requiresTts` | 模板+spokenText 生成脚本并要求 TTS；缺商品名显式提示；超长（显式 `maxChars` 或 `speechEstimates`）→ `compress-script` / `re-voice`，不写 span/时长；`durationPreserved` 由计划写入与实际 span 计算 | `price-consistency` |
| `loudness@1.0.0` | 任意音频片段 | 读角色/轨道/`gainDb`；写铺底 `transforms.gainDb`（需 `loudnessPolicy`），校验响度/峰值/铺底目标 | 无 `loudnessPolicy` → `requires-review`（本地候选 unknown）；有策略时按目标 ± 容差决定是否压低；锁 → 冲突 | `loudness` + `peak-level` |
| `layer@1.0.0` | audio-visual + overlay 片段 | 读图层几何与画幅；写 `transforms.layout` | 画幅边界布局（不强制安全区）；重叠 → `replace-overlay` / `new-track`（不暗中覆盖）；越界 → `clamp-safe-area` / `reduce-font`；纯音频含视觉片段 → `VISUAL_CLIP_IN_AUDIO_PROJECT` | `layer-placement`（`layer-bounds` + `layer-overlap`） |

- 规则位置/适用条件/读写字段/决策/替代项/验证器均在 `RuleDefinition` 中声明；`thresholds` 仅可含 `local-candidate`
  且 `verified: false` 条目。`evaluateRule` 返回 `applied` / `not-applicable` / `missing-data` / `requires-review`（含原因）/
  `conflict`（含 `missing`，锁与缺料并存时不吞锁）/ `invalid`，并携带 `{ id, version, digest }`。
- 验证器输入含指标/证据时返回 `pass` / `fail` / `unknown`；缺失指标、渲染文字或语音证据返回 `unknown`。
  **价格验证器禁止子串匹配**：扫描渲染文本中的所有价格 token，要求边界完整、精度合法（CNY/USD/EUR/GBP 两位、
  JPY 零位小数，拒绝 `¥99.005`、`¥99.001`、`¥99.00.5` 等）且每个 token 的 currency+minorUnits 与源事实一致；
  含多个价格 token 时任一不一致（如 `¥99.00 原价¥199.00`、`原价¥129 现价¥99`）即失败。含价旁白同时核对源事实、
  渲染 token 与 `speech-price-evidence`（`confidence: 'verified'`）。`aggregateValidations([])` 返回 `unknown` 且
  `blocksDelivery: true`；阻断项 `unknown` 不能通过。

## 能力登记（`CAPABILITIES` / `createCapabilityRegistry` / `getCapability` / `registerCapability` / `describeEgress` / `checkCapabilityReady`）

登记 12 个能力（A02 契约与三类模板覆盖）：`video.shot`、`video.overlay`、`video.compose`、`video.recompose`、
`audio.tts`、`audio.select`、`audio.mix`、`audio.import`、`audio.gain`、`audio.preserve`、`restudio.extract`、
`subtitle.revise`。每个描述符带版本、effect、确定性、输入/输出类型、成本（固定或 `unknown`）、时限、可取消、
生成物来源要求、外发范围、适配器要求、检查项、验证器、来源与摘要。
未登记能力返回 `UNKNOWN_CAPABILITY`；`checkCapabilityReady(id, adapters, registry?, version?)` 要求能力已核实
（`CAPABILITY_UNVERIFIED`）、版本匹配（`CAPABILITY_VERSION_MISMATCH`）、所需适配器已绑定（`PROVIDER_UNAVAILABLE`）；
外发前 `describeEgress` 返回数据范围与确认要求。

## 数据选择（`selectProjectData`）

按工程、选区、`authorizedScope`（A02 scope 语义）与预算选择 `spec` / `locks` / `frames-before` / `frames-after` /
`product-image` / `subtitles` / `beats`。固定优先级 `DATA_KIND_PRIORITY` 确定裁减顺序；权限不足进入
`omitted(reason: 'denied')` 并给出 `SCOPE_DENIED`，预算裁减进入 `omitted(reason: 'budget')` 并给出
`BUDGET_TRUNCATED` / `BUDGET_EXCEEDED`，缺资料给出显式 `MissingDataHint`（如 `MISSING_FRAME_BEFORE`、
`MISSING_FRAME_AFTER`、`MISSING_PRODUCT_IMAGE`、`MISSING_SUBTITLES`、`MISSING_BEATS`）。
- `subtitles` 与 `locks` 按 `selection` overlap 裁剪：选区外字幕片段不返回（选区内无字幕给
  `MISSING_SUBTITLES_IN_SELECTION`）；`locks` 只含与选区相交的锁定片段及对应 `clip:` 锁 scope（非 clip scope 保留）。
- 占位 shot（无 `accepted` 且 `references: []`）不能作为前后帧返回：`frames-before` / `frames-after` 显式
  `MISSING_FRAME_BEFORE` / `MISSING_FRAME_AFTER`，不会出现 `refs: []` + `complete`。
- 跨工程/缺工程权限返回 `DENIED`，非法选区/预算/未知种类返回 `INVALID_SELECTION` / `INVALID_BUDGET` /
  `UNKNOWN_DATA_KIND`。`policyDigest` 仅由可信策略字段（工程、修订、选区、请求种类、预算、授权与锁）计算；
  brief/意图/字幕等不可信文本只作为数据返回，不能改变策略。

## 价格传播与锁语义（`planPriceImpact`，对接 A02 契约）

- 价格事实固定为 `PriceFactValue { kind: 'price', currency, minorUnits }`；`formatPriceFact` 只用整数运算确定性
  排版（符号/千分位/小数位与 `spokenText`），`validatePriceFactRaw` 走 A02 `parseContractJson` +
  `validateRawJson('PriceFactValue', raw)`，拒绝浮点 token、负值、非法币种与不安全整数。
- 不可信/不可序列化变更（循环引用、BigInt、`null`）返回 typed `rejected`（`INVALID_FACT`），不抛 `TypeError`。
- 变更作为 A02 `SetFact` 命令经 `validateCommandSubmission` 校验（工程、`fact:product.price` 授权、版本、
  `lockedScopes`）；`DENIED` / `STALE_REV` / `INVALID_SCHEMA` 直接拒绝。
- 传播依据 `Link.hard` 与字段/区间相交：硬依赖进入受影响批次（价签、含价旁白、含价字幕），软参考只给出
  `reviewHints`（`hard: false`）且不改变摘要；未命中的片段与资源保留原摘要进入 `kept`（`digest` 可复核）。
  受影响任务沿 `Task.dependsOn` 传递到下游（如混音、合成）。
- 普通字幕即使 `constraints`/`links` 为空，只要片段 `transforms.subtitleText` 或 `subtitle.text` 含
  `{{product.price}}` 就会被识别并更新；事实含占位符但无字幕片段时返回显式 `MISSING_SUBTITLE_CLIP`，不静默 kept。
- **锁冲突与缺料并存时锁优先**：返回 `status: 'conflict'` / `code: 'LOCKED'`、整批 `diff`、`applied: false`、
  `conflicts` 与 `missing` 同时可见，不部分提交、不吞锁；纯缺料返回 `missing-data` + 显式提示与空 diff。
  烘焙文字返回 `requires-review` 与 `manual-mask` / `partial-regenerate`，不产生直接改字；旁白超长返回
  `compress-script` / `re-voice`，不写 span/时长。

## 配方与经验（`RECIPES` / `defineRecipe` / `verifyRecipe` / `activateRecipe`；`recordExperience` / `reviewExperience` / `retrieveExperiences`）

- 内置三套配方为 `draft` 草稿：`recipe.ad-standard`、`recipe.audio-only-standard`（不含 `audio.tts`）、
  `recipe.adaptation-standard`。`verifyRecipe` 要求 `verifier`、`verifiedAt` 与证据引用并解析全部版本化动作（未知动作
  `UNKNOWN_ACTION`、摘要不符 `ACTION_DIGEST_MISMATCH`、未核实规则/能力 `RULE_UNVERIFIED` / `CAPABILITY_UNVERIFIED`、
  模板不允许能力 `CAPABILITY_NOT_ALLOWED`、未知模板 `UNKNOWN_TEMPLATE`、已退役 `RECIPE_RETIRED`）；`activateRecipe`
  只激活已核实且摘要仍匹配的配方（否则 `RECIPE_UNVERIFIED` / `RECIPE_TAMPERED` / `RECIPE_RETIRED` / `UNKNOWN_TEMPLATE`）。
- `recordExperience` 默认未审核；`reviewExperience` 与 `retrieveExperiences` 都用内容重算 digest 防篡改：
  篡改的记录审核返回 `EXPERIENCE_TAMPERED`，检索时以 `reason: 'tampered'` 排除。审核要求独立审核者
  （自审 `SELF_REVIEW_FORBIDDEN`）、结论与证据引用，审核不可重复；检索只返回显式审核通过（`approved`）且匹配
  场景/模式/可见范围的记录（未审核 `unreviewed`、被拒 `rejected` 等进入 `excluded`），不自动晋升任何建议。
- `buildCacheKey` 覆盖 `projectId`、输入版本、参数、规则版本/摘要、模型与种子；任一维度或工程变化都会改变键，
  防止跨工程缓存泄漏。

## 验证

从 `mixstudio/` 运行：

```bash
npm run lint
npm run typecheck
npm run test:task -- B04
npm run build
npm run test:task -- A01
npm run test:task -- A02
git diff --check
```

`tests/B04/` 仅使用 `tests/A02/fixtures/` 的合成契约向量与显式构造的对抗输入，不代表真实媒体、provider 或验收证据。
