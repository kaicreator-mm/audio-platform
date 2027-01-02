# @mixstudio/knowledge — MixStudio R3 领域知识包（MSR3-B04）

确定性、可追溯、失败关闭的领域知识：广告 / 纯音频 / 改编模板、价签 / 字幕 / 含价旁白 / 响度 / 图层规则、
能力登记、按工程选区权限与预算的数据选择、价格事实传播与锁语义，以及仅显式审核后可检索复用的经验。
所有公开类型与函数由 `src/index.ts` 导出；依赖仅 `@mixstudio/ports`（A02 契约）。

## 来源与版本

- 冻结权威：`docs/implementation/mixstudio-r3/L3.md#4-领域规则和制作`，规划修订 `f96a607f3a31aaacf52c0cefb3df8a34b457167f`，
  L3 文档 sha256 见 `L3_SHA256` 与 `AUTHORITY_DOCS`；每条规则、模板、能力、配方带 `source`（document/section/anchor/
  revision/sha256/verified/requirements）与内容摘要 `digest`。
- `computeRuleDigest` / `computeTemplateDigest` / `computeCapabilityDigest` / `computeRecipeDigest` 可按内容重算摘要；
  规则结果、价格影响结果与验证结果都返回 `{ id, version, digest }` 引用，便于审计定位。
- 未核实配方（`status: 'draft'` / `verification: null`）不能激活；配方只引用版本化动作（规则 / 能力 / 检查项），
  核实记录绑定配方摘要，任何步骤/标题改动都会触发 `RECIPE_TAMPERED`。

## 模板（`TEMPLATES` / `getTemplate` / `listTemplates` / `validateTemplateInput` / `validatePlanForTemplate`）

每个模板保存 `definitionId`、`version`、`fields`、`requiredData`、`allowedCapabilities`、`checks`：

| definitionId | version | mode | 要点 |
|---|---|---|---|
| `mixstudio.template.ad` | `1.0.0` | `audio-visual` | 商品名/售价事实、价签、含价旁白、音乐/环境声、合成与一致性检查 |
| `mixstudio.template.audio-only` | `1.0.0` | `audio` | 采样率/声道/时长规格、至少一条音频源；不要求模型，纯手工可完成 |
| `mixstudio.template.adaptation` | `1.0.0` | `audio-visual` | 来源媒体（源摘要不变）、目标规格、字幕语言/文案；保留原声 |

`validateTemplateInput` 对缺失资料返回显式 `MissingDataHint`（`code` / `field` / `kind` / `message` / `recovery`），
不填充默认值；事实与规格通过 A02 契约校验（`PriceFactValue`、`FactValue`、`ProjectSpec`、`Ref`），产生
`INVALID_FACT` / `INVALID_RESOURCE` / `INVALID_SPEC` / `MODE_MISMATCH`。`validatePlanForTemplate` 对未知能力
（`UNKNOWN_CAPABILITY`）、未核实能力（`CAPABILITY_UNVERIFIED`）、模板不允许能力（`CAPABILITY_NOT_ALLOWED`）、
效果不符（`CAPABILITY_EFFECT_MISMATCH`）与未知/未登记检查项（`UNKNOWN_CHECK`）失败关闭。

## 规则（`RULES` / `getRule` / `evaluateRule` / `runRuleValidator` / `aggregateValidations`）

| rule id/version | 适用条件 | 读写 | 决策与替代项 | 验证器 |
|---|---|---|---|---|
| `price-tag@1.0.0` | audio-visual + 价签目标（`price-consistent-with-fact` 或 `product.price` 链接；按链接区间与选区相交过滤） | 读 `product.price` 等；写 `transforms.priceText/priceCurrency/priceMinorUnits/layout` | currency+minorUnits 确定性排版与安全区布局；烘焙文字 → `manual-mask` / `partial-regenerate`；锁 → 冲突 | `price-tag-text` |
| `subtitle@1.0.0` | audio-visual + 字幕片段（`subtitle-within-frame` / `price-in-subtitle` / `subtitle.source`） | 读 `product.price`、`subtitle.text`；写 `transforms.subtitleText/subtitleLayout` | 确定性断行；`{{product.price}}` 替换；越界 → `split-lines` / `reduce-font`；烘焙文字 → 遮罩/重制 | `subtitle-in-frame` |
| `price-narration@1.0.0` | 含价旁白片段（`price-spoken-matches-fact`） | 读 `product.price`、`product.name`、`narration.template`；写 `transforms.script/priceText/requiresTts` | 模板+spokenText 生成脚本并要求 TTS；缺商品名显式提示；超长（`maxChars` 或 `speechEstimates`）→ `compress-script` / `re-voice`，不写 span/时长 | `price-consistency` |
| `loudness@1.0.0` | 任意音频片段 | 读角色/轨道/`gainDb`；写铺底 `transforms.gainDb`，校验响度/峰值指标 | 旁白重叠时音乐压到 -12 dB、环境 -6 dB（只降不升）；锁 → 冲突 | `loudness` + `peak-level` |
| `layer@1.0.0` | audio-visual + overlay 片段 | 读图层几何与画幅；写 `transforms.layout` | 安全区布局；重叠 → `replace-overlay` / `new-track`（不暗中覆盖）；越界 → `clamp-safe-area` / `reduce-font`；纯音频含视觉片段 → `VISUAL_CLIP_IN_AUDIO_PROJECT` | `layer-placement`（`layer-bounds` + `layer-overlap`） |

- 规则位置/适用条件/读写字段/决策/替代项/验证器均在 `RuleDefinition` 中声明；`evaluateRule` 返回
  `applied` / `not-applicable`（含未满足条件）/`missing-data` / `requires-review`（含替代项与原因）/
  `conflict`（锁）/`invalid`，并携带 `{ id, version, digest }`。
- 验证器输入含指标或证据时返回 `pass` / `fail` / `unknown`；指标、渲染文字或语音证据缺失时返回 `unknown`，
  `aggregateValidations` 对阻断项 `unknown` 保持 `blocksDelivery: true`（不通过）。价格一致性与含价旁白要求
  源事实、渲染文字及 `speech-price-evidence`（`confidence: 'verified'`）三者一致。

## 能力登记（`CAPABILITIES` / `createCapabilityRegistry` / `getCapability` / `registerCapability` / `describeEgress` / `checkCapabilityReady`）

登记 12 个能力（A02 契约与三类模板覆盖）：`video.shot`、`video.overlay`、`video.compose`、`video.recompose`、
`audio.tts`、`audio.select`、`audio.mix`、`audio.import`、`audio.gain`、`audio.preserve`、`restudio.extract`、
`subtitle.revise`。每个描述符带版本、effect、确定性、输入/输出类型、成本（固定或 `unknown`）、时限、可取消、
生成物来源要求、外发范围、适配器要求、检查项、验证器、来源与摘要。
未登记能力返回 `UNKNOWN_CAPABILITY`；provider 能力未绑定适配器时 `checkCapabilityReady` 返回
`PROVIDER_UNAVAILABLE`；外发前 `describeEgress` 返回数据范围与确认要求。

## 数据选择（`selectProjectData`）

按工程、选区、`authorizedScope`（A02 scope 语义）与预算选择 `spec` / `locks` / `frames-before` / `frames-after` /
`product-image` / `subtitles` / `beats`。固定优先级 `DATA_KIND_PRIORITY` 确定裁减顺序；权限不足进入
`omitted(reason: 'denied')` 并给出 `SCOPE_DENIED`，预算裁减进入 `omitted(reason: 'budget')` 并给出
`BUDGET_TRUNCATED` / `BUDGET_EXCEEDED`，缺资料给出显式 `MissingDataHint`（如 `MISSING_FRAME_BEFORE`、
`MISSING_PRODUCT_IMAGE`、`MISSING_SUBTITLES`、`MISSING_BEATS`）。跨工程/缺工程权限返回 `DENIED`，非法选区/预算/
未知种类返回 `INVALID_SELECTION` / `INVALID_BUDGET` / `UNKNOWN_DATA_KIND`。`policyDigest` 仅由可信策略字段
（工程、修订、选区、请求种类、预算、授权与锁）计算；brief/意图/字幕等不可信文本只作为数据返回，不能改变策略。

## 价格传播与锁语义（`planPriceImpact`，对接 A02 契约）

- 价格事实固定为 `PriceFactValue { kind: 'price', currency, minorUnits }`；`formatPriceFact` 只用整数运算确定性
  排版（符号/千分位/小数位与 `spokenText`），`validatePriceFactRaw` 走 A02 `parseContractJson` +
  `validateRawJson('PriceFactValue', raw)`，拒绝浮点 token、负值、非法币种与不安全整数。
- 变更作为 A02 `SetFact` 命令经 `validateCommandSubmission` 校验（工程、`fact:product.price` 授权、版本、
  `lockedScopes`）；`DENIED` / `STALE_REV` / `INVALID_SCHEMA` 直接拒绝。
- 传播依据 `Link.hard` 与字段/区间相交：硬依赖进入受影响批次（价签、含价旁白、含价字幕），软参考只给出
  `reviewHints`（`hard: false`）且不改变摘要；未命中的片段与资源保留原摘要进入 `kept`（`digest` 可复核）。
  受影响任务沿 `Task.dependsOn` 传递到下游（如混音、合成）。
- 锁冲突（片段 `locked`、`lockedScopes` 的 `clip:` / `fact:` / `task:`）返回整批 `diff`、`applied: false`、
  `status: 'conflict'` / `code: 'LOCKED'`，不部分提交。烘焙文字返回 `requires-review` 与
  `manual-mask` / `partial-regenerate`，不产生直接改字；旁白超长返回 `compress-script` / `re-voice`，不写 span/时长；
  缺商品名等资料返回 `missing-data` 与显式提示、`diff` 为空。

## 配方与经验（`RECIPES` / `defineRecipe` / `verifyRecipe` / `activateRecipe`；`recordExperience` / `reviewExperience` / `retrieveExperiences`）

- 内置三套配方为 `draft` 草稿：`recipe.ad-standard`、`recipe.audio-only-standard`、`recipe.adaptation-standard`。
  `verifyRecipe` 要求 `verifier`、`verifiedAt` 与证据引用并解析全部版本化动作（未知动作 `UNKNOWN_ACTION`、摘要不符
  `ACTION_DIGEST_MISMATCH`、未核实规则/能力 `RULE_UNVERIFIED` / `CAPABILITY_UNVERIFIED`）；`activateRecipe` 只激活
  已核实且摘要仍匹配的配方（否则 `RECIPE_UNVERIFIED` / `RECIPE_TAMPERED`）。
- `recordExperience` 默认未审核；`reviewExperience` 要求独立审核者（自审 `SELF_REVIEW_FORBIDDEN`）、
  结论与证据引用，审核不可重复；`retrieveExperiences` 仅返回显式审核通过（`approved`）且匹配场景/模式/可见范围的
  经验（未审核 `unreviewed`、被拒 `rejected` 等进入 `excluded`），不自动晋升任何建议。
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
