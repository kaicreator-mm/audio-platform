# audio-platform — 项目与 DKE 领域范围分析 R0

> **状态：SCOPE_CANDIDATE / DOC_AND_CODE_SAMPLED / NOT_KNOWLEDGE_QUALIFIED**  
> 日期：2026-11-10；研究分支：`dke/domain-scope-r0`；固定起点：`main@56ba4fd888f85ac3a035575759b12f8e4a61634b`。  
> 本文是领域范围研究，不是 Product/L1 或 L2 修订，不执行 DKE 知识晋升、Element Freeze、Domain Package 生成、自动发布或部署。项目正式版号/当前实现状态由原仓库冻结规范及 GitHub Issue/PR 管理；本文不得改变它们。
>
> 证据等级：已阅读 README、代表性产品文档和一处核心业务源码；未逐行检查全仓、所有测试与外部专业来源。源代码能证明该提交的行为/策略，**不能单独证明行业普遍真理**。

## 1. 项目分析

- **项目定位**：专业音乐与音频制作的知识驱动型生产工作台。
- **主要用户/利益方**：音频工程师、播客/音乐制作人员、专业内容生产团队。
- **产品要解决的任务**：音频资产与目标 → 评估/测量 → 选择处理技术 → 执行 → 客观指标 + 人工听评 → 交付与复盘。
- **版本与事实边界**：v1.6.0 Standalone Audio Capability Baseline；foundation 完成不意味着所有模型和专业听感质量已获验证。
- **核心实现结构（仅作为定位领域边界的线索）**：
- packages/audio-production/src/audio_production/{contracts,planner,workflows,decision,benchmark}.py
- packages/audio-harness/、packages/audio-providers/（专业规则与具体处理器分离）
- verticals/burmese-music/（地域/风格特定知识）
- docs/implementation/v1.6/STATUS.md（尚待真人听评等资格限制）

## 2. 涉及的知识领域与候选子域

### 1. 声学/媒体信号与测量
采样率、通道、响度、峰值、噪声、伪影与信号测量前提。

**候选 Element 边界**：先作为可审查的业务 Context。需经过词汇/关系/CQ/独立语义审核后，才能决定是父 Element、子 Element、跨域 Semantic Element，还是普通知识记录。

### 2. 音频修复、混音、母带实践
源诊断、变换的适用场景、参数取舍、预期副作用与交付质量。

**候选 Element 边界**：先作为可审查的业务 Context。需经过词汇/关系/CQ/独立语义审核后，才能决定是父 Element、子 Element、跨域 Semantic Element，还是普通知识记录。

### 3. 音乐结构与制作策略
声部、节奏、音高、分离/降噪等能力适用性；缅甸音乐作为专门子域候选。

**候选 Element 边界**：先作为可审查的业务 Context。需经过词汇/关系/CQ/独立语义审核后，才能决定是父 Element、子 Element、跨域 Semantic Element，还是普通知识记录。

### 4. 专业审查与效果证据
DecisionPacket、Measurement、AB 对比、听评、Benchmark、处理前后可追溯性。

**候选 Element 边界**：先作为可审查的业务 Context。需经过词汇/关系/CQ/独立语义审核后，才能决定是父 Element、子 Element、跨域 Semantic Element，还是普通知识记录。

## 3. DKE 应纳入知识范围的内容

- Concept：AudioAsset、Measurement、OperationGoal、SignalCondition、ProcessingTechnique、AuditoryArtifact、DeliveryProfile。
- Rule：测量前提、能力可用/许可约束、过度处理和不可接受伪影的负例。
- Practice：Source Inspection → 处理计划 → A/B 比较 → 交付 QC。
- Evidence：可复现测量、音频片段身份、人工听评与模型适用性；支持不确定性。

每条正式候选都应标注：`knowledgeId`、`sourceRepo`、`sourceCommit`、`sourcePath/locator`、`sourceKind`、`domainScope`、`applicability`、`claimStatus`、`evidenceRefs`、`conflicts`、`knownUnknowns`、`derivedFrom`、`reviewDecision`。项目规则、代码行为、外部领域事实、真实观察、LLM 推论必须分类；不能仅凭同名术语合并知识实体。

## 4. 不纳入或须保持外部引用的范围

- FFmpeg、Torch、PyTorch 权重、队列和存储实现不等同声学规律；不复制第三方受限模型/素材。
- Provider MISSING_DEPENDENCY / requires_model 时不将模型能力写成已可运行的专业技能。
- 对音质的主观判断不能被有限自动基准替代。

## 5. 现有资料、源码证据及后续源清单

- [`README.md`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/README.md)
- [`docs/product/PRD-v1.6.0.md`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/docs/product/PRD-v1.6.0.md)
- [`docs/implementation/v1.6/STATUS.md`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/docs/implementation/v1.6/STATUS.md)
- [`docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md)
- [`packages/audio-production/src/audio_production/contracts.py`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/packages/audio-production/src/audio_production/contracts.py)
- [`packages/audio-production/src/audio_production/workflows.py`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/packages/audio-production/src/audio_production/workflows.py)
- [`verticals/burmese-music/`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/verticals/burmese-music/)

**本轮直接抽样的实现证据**：`packages/audio-production/src/audio_production/contracts.py` Git Blob `571940b6f1eaed77030805fab8964cc70ea670d2`，见 [固定源码](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/packages/audio-production/src/audio_production/contracts.py)。其他路径是已定位的后续审计入口，尚未宣称所有子文件及测试都完成检查。

### 跨项目依赖与知识所有权

- Restudio 可消费声音修复、转写、配音等音频能力，但继续拥有源内容→目标内容的业务决策。
- Formula 的视觉质量与 Audio 的听感质量可共享评价方法框架，但专业评价标准不可混用。

## 6. 领域验证问题（CQ）与反例设计

1. **CQ1**：某处理技术对哪些信号特征和目标有适用证据与风险？
2. **CQ2**：给定测量及听评记录，处理后能否声称交付质量满足目标？
3. **CQ3**：不同音源/不同模型版本的比较结果哪些可复用、哪些必须重评？
4. **CQ4**：哪些音频建议只是一条工程偏好而非已经通过实验的结论？

每条 CQ 应支持正例、来源缺失、冲突/过期、版本漂移及错误归属负例；UNKNOWN、NEEDS_REVIEW 等不能被结构验证 PASS 静默提升为事实认定。

## 7. 当前缺口与下一步 DKE 准备

- 人类/专业音乐人听评仍是未闭合的语义验证门禁。
- 高性能模型/GPU/许可证差异需要作为证据边界，不应生成虚假的成功知识。

**下一阶段最小工作单元**：以本文件和 pinned main SHA 为研究起点，先确定权威产品版本/分支，完整列出业务源文档与规则/契约/测试文件，生成按来源分组的 Concept/Rule/Case/Relation 候选清单；逐条标注文档↔源码 `MATCH/DOC_ONLY/CODE_ONLY/CONFLICT`，再进行多策略 Element 拆分与源先行独立语义评价。仅在审查之后考虑 DIS/AOT 消费。

**显式未完成项**：`FULL_SOURCE_INVENTORY=NOT_RUN`，`EXTERNAL_DOMAIN_ORACLE=NOT_RUN`，`INDEPENDENT_SEMANTIC_REVIEW=NOT_RUN`，`CANONICAL_KG=NOT_BUILT`，`DOMAIN_BLUEPRINT=NOT_FROZEN`，`DIS_PACKAGE_CONSUMPTION=NOT_RUN`。

## 8. DKE 研究协作权威

DKE 方法与跨项目 Demo 证据索引在 [domain-forge #209](https://github.com/kaicreator-mm/domain-forge/issues/209)，Blueprint 产品候选在 [#207](https://github.com/kaicreator-mm/domain-forge/issues/207)。本文件是 **kaicreator-mm/audio-platform 自身的知识领域输入清单**；不复制原项目业务代码到 domain-forge、不预设 LinkML 正式采用、不将文档本身当作知识资格证书。
