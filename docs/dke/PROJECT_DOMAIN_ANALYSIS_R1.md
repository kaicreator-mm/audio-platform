# audio-platform — DKE 项目与领域分析 R1：证据化深化

> **SCOPE_CANDIDATE_R1 / NOT_KNOWLEDGE_QUALIFIED**；日期 2026-11-10。研究分支 `dke/domain-scope-r0` 从 `main@56ba4fd888f85ac3a035575759b12f8e4a61634b` 创建。保留 [R0](PROJECT_DOMAIN_ANALYSIS_R0.md) 原始领域范围；本文是**可复核的增量细化**，不是独立创建一份同名领域真相。已读真实代码/现有测试文本，但未运行测试或逐行完成整个代码库的扫描。
>
> 主题：**专业音频制作/音频信号与证据化质量判断**。此处说的是项目含有哪些 DKE 知识候选，而非产品是否已交付成功，更不是所有专业知识的真实性证明。

## 一、候选知识领域/子领域/边界

| 领域 Context | 具体知识、关系、过程 | 领域所有者与外部边界 |
| --- | --- | --- |
| 音频信号与可复现测量 | 媒体/采样/信号特征/测量前提 | 专业信号来源与测量模型；工具 Provider 仅执行 |
| 音频处理与制作技术 | 修复/分析/混音/母带/处理参数和副作用 | 音频工程专业来源，不等于某个依赖库的内部实现 |
| 音乐创作与风格 | 音乐结构/编配/声部/缅甸音乐特定经验 | Music Harness 自有专业实践；须区分版权/风格判断 |
| 质量/人类听评 | 测量、交付指标、DecisionPacket、人工审听 | 专业审稿及基准；不自动将 DSP 执行成功当成听感质量 |

**Element 原则**：上表 Context 是知识范围入口，不自动映射为一个 Element、函数或 Package。全局约束需要明确 owner 与反例；1 个 Claim 不对应 1 个 Element。资料冲突时保存状态及来源，不凭 LLM 置信度抢夺行业权威。

## 二、证据来源（精确输入与阅读边界）

| 类别 | 来源 | Blob / 状态 | 当前能证明 |
| --- | --- | --- | --- |
| 主要代码 | [`packages/audio-production/src/audio_production/contracts.py`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/packages/audio-production/src/audio_production/contracts.py) | `571940b6f1eaed77030805fab8964cc70ea670d2` | 该提交的实现/业务契约 |
| 对应测试 | [`tests/test_audio_production.py`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/tests/test_audio_production.py) | `05bb87867302019cc7d3d00feae417bb03ca5897` | 已定义的断言、负例；**未在本轮执行** |
| 产品文档 | [`docs/product/PRD-v1.6.0.md`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/docs/product/PRD-v1.6.0.md) | 完整 Blob 待 SC01 对齐 | 项目规定的期望，不等于外部专业事实 |
| 产品文档 | [`docs/implementation/v1.6/STATUS.md`](https://github.com/kaicreator-mm/audio-platform/blob/56ba4fd888f85ac3a035575759b12f8e4a61634b/docs/implementation/v1.6/STATUS.md) | 完整 Blob 待 SC01 对齐 | 项目规定的期望，不等于外部专业事实 |

本分支 R1 中只引用源数据，不复制凭据、用户信息或受限制的第三方内容。一个引用来源的文件路径若将来变化，必须重新绑定新的精确 Git Blob 并记录原来的历史结论。

## 三、待抽取的结构化知识候选（不是已晋升知识）

| 编号 | 可验证的具体候选 | 来源类别 | 线索 | 必须能识别的失败/反例 |
| --- | --- | --- | --- | --- |
| A-01 | AudioOperation 不等同 Job，必须带 goal/输入媒体/固定 Harness snapshot | PROJECT_POLICY | contracts.py AudioOperation | 缺少 source artifact 却声称完整操作 |
| A-02 | 计划只能调用注册且可用的 AudioCapability；不能捏造提供商能力 | IMPLEMENTATION_BEHAVIOR | test_audio_production.py 测试 registered cap 与拒绝不存在 ID | AI 生成 audio.magic.nonexistent 仍被允许 |
| A-03 | DecisionPacket 包含选用动作、替代方案/风险/验证计划，不可仅靠执行码判断专业质量 | PROJECT_POLICY | contracts.py DecisionPacket | operation succeeded 但主观失真严重却宣称母带合格 |
| A-04 | 声学质量技术阈值和处理参数的跨曲目泛化 | EXTERNAL_DOMAIN_CLAIM_CANDIDATE | v1.6 PRD | 将特定测试音频的处理成功推及所有音源 |

知识候选后续需要 `id`、`source SHA + locator`、`kind`、`predicate/subject/object`、`applicability`、`review status`、`evidence/contradiction`、`scope owner`、`consumer impact`。以上 PROJECT_POLICY / IMPLEMENTATION_BEHAVIOR / EVIDENCE_STATUS / EXTERNAL_DOMAIN_CLAIM_CANDIDATE 是候选性质标签，**不是 DKE 已批准的规范 enum**，避免另造正式 schema。

## 四、Competency Questions 与负面测试

| CQ | 需要回答 | 核心反例/拒绝条件 |
| --- | --- | --- |
| CQ1 | 某处置在指定采样/音色/目标下有何客观指标、已知副作用及专业听评？ | 同一数值门槛导致不可接受听感 |
| CQ2 | Provider 缺席或模型许可不足时还能给哪些可信结论？ | 伪装存在相应处理能力 |

每个 CQ 应在产生图谱后逐个证明它由正确 Scope 中的 source/claim/relation 回答；全局聚合引用完备不等于本 Scope 的 CQ 真正可答。来源缺失、修订、适用范围不符必须 UNKNOWN 或 STALE，不给虚假的 SUCCEEDED。

## 五、可并行继续做的两个实事

1. 全量扫描 audio-production workflows、audio-providers 注册目录及专业测试案例；区分算法注册/真实执行/人工听评。
2. 针对一段经许可的音频材料制作原始/变更/反例来源图谱，并标测量 vs 审稿资格。

本轮的深度边界：**单条代表性源码 + 一条真实测试源码 + 相关 PRD/README 入口**；尚未完成所有核心模块目录逐文件抽取、外部可靠性调查、模型/人工独立审核、知识冲突裁决、跨版本消费者归因。不能因文件读回成功宣称 DKE Conformance PASS。

`DOMAIN_SCOPE_CANDIDATE=YES`；`FULL_CORPUS=NOT_BUILT`；`SCHEMA_ADOPTED=NO`；`ELEMENT_FREEZE=NO`；`SAP_QUALIFIED=NO`；`DIS_PACKAGE=NOT_GENERATED`。

## 六、统一协调入口

DKE 证据/验证方法仍以 [domain-forge #209](https://github.com/kaicreator-mm/domain-forge/issues/209) 作为唯一主索引。未来正式知识生产需先建立源有效期、外部权威映射、知识候选资格及失效反例；不得与原项目的业务 Product/L1 决策混并。