# audio-platform — Five-stage business/domain preparation R2

> 2026-11-10 · [devkit Issue #5](https://github.com/kaicreator-mm/devkit/issues/5) · **BOUNDED BUSINESS MODEL CANDIDATE / NOT DKE QUALIFIED**. 现有 [R0](PROJECT_DOMAIN_ANALYSIS_R0.md) 与 [R1](https://github.com/kaicreator-mm/audio-platform/blob/8dc852b903e59b4ae37106cf3390b52642fe80c2/docs/dke/PROJECT_DOMAIN_ANALYSIS_R1.md) 保留。固定来源 `56ba4fd888f85ac3a035575759b12f8e4a61634b`。完整跟踪路径/Blob 索引 [SOURCE_PATH_INVENTORY_R2.json](https://github.com/kaicreator-mm/audio-platform/blob/82b5bfd52eb8e0ae763eb20decc353a4e915623d/docs/dke/SOURCE_PATH_INVENTORY_R2.json) 只是完整路径枚举，不是语义审计。

## G1 Project Intent / 项目目标

音频工程师/播客与音乐制作团队根据输入资产、听觉问题和交付目标选择合适专业处理并对结果负责，而不是堆积未验证的处理模型。

**主体/职责**：素材所有者／制作工程师／Audio Harness 计划与 Capability 注册／专业听评者／版权与素材许可方。

**完成的业务含义**：有明确目标、前提、来源、审核与交付/恢复事件；未经真实用户或专业评价不得把流程执行成功推断为用户价值/业务效果成功。非目标为大而全平台重写、无源世界知识、DKE 直接替代 Product、创造没有来源的业务权威。

## G2 Business System / 完整业务体系候选

### 目标驱动端到端流程
1. 登记可授权使用的源音频、技术参数、交付媒介和目标
2. 记录可测量问题（噪声、响度等）与需专家主观判断的目标
3. 仅从已注册且可用的 AudioCapability 产生候选计划，输出 DecisionPacket
4. 按声明 Provider 执行音频处理，保存输入/参数/版本/结果与回退
5. 比较客观测量和主观听评；审听不通过则修订或退回
6. 完成交付质量/素材权利检查、导出并复盘 Case→Rule 候选

### 业务对象与生命周期
- AudioAsset/MediaMetadata 输入资产与采样属性
- AudioOperation/Goal/Capability/Provider 能力和执行前提
- ProcessingPlan/DecisionPacket/Alternative/Risk 不等于成品质量
- Measurement/Evaluation/HumanListeningJudgment 量化与主观真值分开
- Deliverable/Revision/Provenance 输入与输出的版权及版本关联

### 不成功/反例路径（应作为 Failure Recovery 输入）
- 没有合法源音频或来源许可却宣称可公开发布
- 请求未注册 Capability 或 Provider 不支持的任务时仍自动执行
- DSP 工作成功但试听存在严重失真却自动标记专业质量合格

该模型覆盖主要业务路径但不是‘所有业务文件已逐项核对’；G2 验收仍需以冻结 Product、业务源码、测试、真实异常案例逐项审查，检查隐含审批、角色转换及恢复语义。

## G3 Domain System / 领域体系候选

以下为已记录 R1 Context 的工作底稿，**当前没有相应 Element/Package 冻结资格**。额外的跨域事实所有权约束：音频信号与测量的理论依据归专业信号资料；音频处理规则归工程专业资料；Provider 只拥有处理行为与成本，不能发布普遍声学规则；真实听觉判断由独立听评者持有。

## 一、候选知识领域/子领域/边界

| 领域 Context | 具体知识、关系、过程 | 领域所有者与外部边界 |
| --- | --- | --- |
| 音频信号与可复现测量 | 媒体/采样/信号特征/测量前提 | 专业信号来源与测量模型；工具 Provider 仅执行 |
| 音频处理与制作技术 | 修复/分析/混音/母带/处理参数和副作用 | 音频工程专业来源，不等于某个依赖库的内部实现 |
| 音乐创作与风格 | 音乐结构/编配/声部/缅甸音乐特定经验 | Music Harness 自有专业实践；须区分版权/风格判断 |
| 质量/人类听评 | 测量、交付指标、DecisionPacket、人工审听 | 专业审稿及基准；不自动将 DSP 执行成功当成听感质量 |

**Element 原则**：上表 Context 是知识范围入口，不自动映射为一个 Element、函数或 Package。全局约束需要明确 owner 与反例；1 个 Claim 不对应 1 个 Element。资料冲突时保存状态及来源，不凭 LLM 置信度抢夺行业权威。

## G4 Knowledge Scope / 应纳知识范围

将这些项目规则/实现行为/外部 Claim 拆开：

## 三、待抽取的结构化知识候选（不是已晋升知识）

| 编号 | 可验证的具体候选 | 来源类别 | 线索 | 必须能识别的失败/反例 |
| --- | --- | --- | --- | --- |
| A-01 | AudioOperation 不等同 Job，必须带 goal/输入媒体/固定 Harness snapshot | PROJECT_POLICY | contracts.py AudioOperation | 缺少 source artifact 却声称完整操作 |
| A-02 | 计划只能调用注册且可用的 AudioCapability；不能捏造提供商能力 | IMPLEMENTATION_BEHAVIOR | test_audio_production.py 测试 registered cap 与拒绝不存在 ID | AI 生成 audio.magic.nonexistent 仍被允许 |
| A-03 | DecisionPacket 包含选用动作、替代方案/风险/验证计划，不可仅靠执行码判断专业质量 | PROJECT_POLICY | contracts.py DecisionPacket | operation succeeded 但主观失真严重却宣称母带合格 |
| A-04 | 声学质量技术阈值和处理参数的跨曲目泛化 | EXTERNAL_DOMAIN_CLAIM_CANDIDATE | v1.6 PRD | 将特定测试音频的处理成功推及所有音源 |

知识候选后续需要 `id`、`source SHA + locator`、`kind`、`predicate/subject/object`、`applicability`、`review status`、`evidence/contradiction`、`scope owner`、`consumer impact`。以上 PROJECT_POLICY / IMPLEMENTATION_BEHAVIOR / EVIDENCE_STATUS / EXTERNAL_DOMAIN_CLAIM_CANDIDATE 是候选性质标签，**不是 DKE 已批准的规范 enum**，避免另造正式 schema。

DKE 输入应区分 `PROJECT_POLICY`、`IMPLEMENTATION_BEHAVIOR`、`EXTERNAL_DOMAIN_CLAIM_CANDIDATE`、`OBSERVED_CASE`、`LLM_CANDIDATE`。凡因变量/测试套件/框架存在的工程事实，仅可保留为实现行为，不可直接推广为行业科学或商业效果规律。所有 Claim 需要 repo、commit、blob、locator、owner、applicability、validity window、counterexamples、license 和 review status。

## G5 Extraction Readiness / 版本化准备清单

### SC01/SC02 Source & Authority
- 固定研究源 `56ba4fd888f85ac3a035575759b12f8e4a61634b`；完整 Git tracked blob 路径、分类与 hash 见 [R2 清单](https://github.com/kaicreator-mm/audio-platform/blob/82b5bfd52eb8e0ae763eb20decc353a4e915623d/docs/dke/SOURCE_PATH_INVENTORY_R2.json)。清单的分类是机器路径启发式，不证明这个文件对业务知识有贡献；需要人工筛出‘相关业务源’并验证许可。
- 业务现行版本、权威 PRD/Issue/Tag 与产品代码之间仍要做完整 currentness 校准。静态 source SHA 只有锁定，绝不代表没有新的有效版本。
- R1 已定位一处业务源码与第二个测试/源码见证，属于 `BOUNDED_SOURCE_READ`，不是本轮测试执行证据。相关原始路径/Blob 与 Claim 见 [R1](https://github.com/kaicreator-mm/audio-platform/blob/8dc852b903e59b4ae37106cf3390b52642fe80c2/docs/dke/PROJECT_DOMAIN_ANALYSIS_R1.md)。

### SC03 文档—代码—测试有界核查

**当前已知的具体对应关系**：AudioOperation vs Job/Capability 和 DecisionPacket 由 R1 精确 contracts.py 及 test_audio_production.py 提供有界文本证据；专业质量结论只有模型或模板不足以成立。

目前结果只可标 `BOUNDED_TEXT_SUPPORT`。完整 `DOC_CODE_TEST_MATRIX` 尚未运行，必须逐相关源区分 `MATCH / DOC_ONLY / CODE_ONLY / CONFLICT / EXTERNAL_ORACLE_REQUIRED`，测试源码里写有断言不等于测试通过。

### SC04 最小知识与 CQ 验证包
1. 一段录音的信噪比改善能否代表成品主观听感已经合格？
2. 计划中引用的 Capability 缺失时系统返回什么而非虚构音频转换能力？
3. 曲目/采样率或听评标准变化后哪些加工参数与质量结论应作废？

按每条 CQ 创建有来源的正例、反例、过期、源冲突、错误所有权与 `UNKNOWN`，必须由真正独立的语义 Oracle 判断；不能用一次模型自答替代专业评价。先形成 3–5 个 Claim + 一条真实跨 Context Relation + 2–3 CQ 的有限切片，再交 [domain-forge #209](https://github.com/kaicreator-mm/domain-forge/issues/209) 做可证伪实验。

### SC05 仍未关闭的条件

完整处理工作流、测试夹具/环境执行、音乐版权/专业工程资料和真实盲听收据均未闭合。

**门禁**：`G1=STRUCTURED_CANDIDATE`，`G2=BUSINESS_MODEL_CANDIDATE`，`G3=CONTEXT_CANDIDATE`，`G4=KNOWLEDGE_SCOPE_CANDIDATE`，`G5=PATHS_ENUMERATED_ONLY`；`EXTRACTION_READY=NO`；`INDEPENDENT_ORACLE=NOT_RUN`；`SAP_QUALIFIED=NO`；`ELEMENT_FREEZE=NO`；`DIS_PACKAGE=NOT_GENERATED`。

**推进规则**：本项目 DKE 分支是业务事实输入；devkit #5 只汇总 exact-SHA 与阶段判定，domain-forge #209 独立承载正式提取/资格/演化收据。后续更新 G1..G5 必须源先行地核查实际冲突与反例，不能以 R2 文档存在就打勾。
