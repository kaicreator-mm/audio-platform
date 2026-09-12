# Audio Platform PRD v1.5.0
## Music & Audio Domain Harness

- **版本**：v1.5.0
- **状态**：Draft for Review
- **产品阶段**：Post-v1.4 Engineering Foundation → Domain Harness Productization
- **目标发布日期**：未冻结
- **前置版本**：v1.4.1 Release & Architecture Closure
- **文档语言**：中文
- **产品类型**：AI-native Music & Audio Production Platform
- **核心主题**：Executable / Versioned / Evolving Music & Audio Domain Harness

---

# 0. Executive Summary

Audio Platform v1.5.0 的目标，不是继续把平台扩展成一个“功能更多的 AI 音频后台”，也不是与 DAW、Suno 类生成产品或单一自动混音/母带工具直接竞争。

v1.5.0 将产品核心正式转向 **Music & Audio Domain Harness（音乐与声音领域 Harness）**：

> **Audio Platform 是一个 AI 原生的音乐与声音生产平台，其核心是一个可执行、可版本化、并能够持续演化的 Music & Audio Domain Harness。系统把人类长期积累的音乐创作、录音、声音设计、编辑、混音、母带、修复等专业实践，转换为 Workflow、Technique、Pattern、Decision Model、Constraint、Validation 等机器可执行的领域原语，用于约束和指导通用 LLM 在真实音乐与声音生产任务中进行分析、判断、规划、执行和验证。真实生产过程产生的 Evidence、人工修改、异常案例和结果，通过 Cairn 与 dx-service 进入受治理的知识与推理闭环，持续推动 Harness 的补充、验证、修正和演化；人主要审核高价值决策、例外和规则，而不是持续审核重复案例。**

该版本的产品价值不建立在某个特定 LLM 或音乐生成模型之上，而建立在可持续积累的 **Music & Audio Engineering Harness Corpus** 上。

v1.5.0 将重点完成四件事：

1. 建立机器可执行的 Music & Audio Domain Harness 模型与运行时；
2. 用 Harness 驱动 Goal-first UI、动态结构化表单和预生成选择项，降低自然语言对话依赖；
3. 将重复案例审核逐步升级为 Rule-first Review；
4. 建立 Audio Platform → Evidence → Cairn → dx-service → Harness Proposal → Validation → Human Approval → New Harness Version 的可治理演化闭环。

---

# 1. 背景

## 1.1 当前代码基线

当前 v1.4 代码已经不是早期脚手架，而是一套具有较完整工程底座的内部 Audio Platform。现有代码和文档已经具备以下主要能力：

- Song / Library
- Asset 上传、导入与存储
- Audio Analysis
- Version / Version DAG
- Durable Jobs / Worker
- Diagnosis
- Eval Runs / Evidence
- QC Workbench
- Performer Tasks
- Performance Orders
- Operations / Activities / System Status
- Production Web / Ops Web
- PostgreSQL 持久化
- Redis / RQ 执行层
- S3 / SeaweedFS 等存储适配
- FastAPI API
- React Ops Web
- MiniMax Music Generation Provider
- readiness / metrics / diagnostics
- architecture tests / OpenAPI contract / E2E gate 基础

当前工程底座已经能够承载下一阶段产品化，而不需要重新开发 Asset、Job、Analysis、Evidence、Version、QC 等基础能力。

## 1.2 当前主要缺口

现有系统的主要问题已经从“基础能力缺失”转向“产品方法论与领域智能不足”：

### A. UI 仍偏 Module-first

当前 UI 更接近后端对象映射：

- Songs
- Assets
- Analysis
- Versions
- Jobs
- Evidence
- Eval
- QC
- Operations

这对工程人员清晰，但不完全符合专业用户的任务思维。

用户真正考虑的是：

- “这首歌现在做到哪一步？”
- “这个人声为什么听起来刺耳？”
- “接下来应该检查什么？”
- “我想让副歌更有冲击力，有哪些专业方法？”
- “哪些结果需要我确认？”
- “为什么系统建议这样处理？”

### B. LLM 如果只靠自然语言 Prompt，专业稳定性不足

裸 LLM 即使拥有音频工具，也不等于专业声音工程师或音乐制作人。缺少：

- 专业流程
- 使用条件
- 决策顺序
- 反例
- 处理风险
- 上下文约束
- 验证方法
- 专业术语之间的结构关系

### C. 人工审核仍可能停留在 Case-first

如果每次相似 QC、诊断或生产异常都由人逐条审核，人工成本会随任务量线性增长。

### D. 已有专业知识未成为机器可执行资产

大量音乐与声音领域知识存在于：

- 专业教材
- 公开课程
- 标准
- DAW / Plugin 文档
- 技术论文
- 专业制作笔记
- 公开访谈
- 工程实践文章
- Mix / Master breakdown
- 开源音频工程项目
- 人类长期积累的创作与处理经验

但它们大多仍然以“供人阅读”的形式存在，没有被转换为 LLM 可以稳定执行的专业 Harness。

---

# 2. L1 Product Evidence 结论

v1.5.0 基于已经完成的 L1 Product Evidence Research。

## 2.1 L1 Verdict

**PASS / Proceed**

核心判断：

- “LLM 进入真实音乐生产 Workflow”已经被商业产品、研究和开源项目共同验证；
- “LLM + Tools”正在迅速商品化，仅增加更多 Tool 不足以形成长期差异化；
- 市场正在从一次性音乐生成转向多轨、编辑、Agent、DAW 工程和迭代式生产；
- 已经出现早期项目将 Mix Skill、Workflow、Plugin Knowledge、Quality Gate 等做成可复用 AI Skill；
- 当前模型在真实音乐感知、专业判断与复杂上下文中仍然存在明显不足；
- 专业用户更容易接受“AI 提供专业 starting point / candidate / structured assistance”，而不是不可解释的黑箱最终决定。

因此，Audio Platform 的差异化应建立在：

> **不是让 LLM 拥有更多工具，而是让 LLM 按照被验证的人类专业方法工作。**

---

# 3. Product Thesis

## 3.1 中文正式定义

**Audio Platform 是一个 AI 原生的音乐与声音生产平台，其核心是一个可执行、可版本化、并能够持续演化的 Music & Audio Domain Harness。**

系统将人类长期积累的音乐创作与声音工程专业方法，转换为机器可执行的：

- Workflow
- Technique
- Pattern
- Decision Model
- Constraint
- Validation
- Checklist
- Failure Mode
- Remediation
- Anti-pattern
- Example

这些领域原语共同约束和指导通用 LLM，使其能够按照专业音乐人、制作人、录音师、混音师、母带工程师和声音工程师的工作方法，在真实生产任务中进行：

- Observe
- Analyze
- Diagnose
- Plan
- Decide
- Execute
- Compare
- Validate
- Escalate

真实生产中的 Evidence、人工修改、失败结果、异常案例和成功经验持续进入 Cairn 与 dx-service，经过知识治理、冲突处理、条件化推理、泛化和验证后，形成新的 Harness Proposal，并通过人类审核与回放验证升级为新的 Harness Version。

## 3.2 核心资产

长期核心资产定义为：

**Music & Audio Engineering Harness Corpus**

而不是：

- 某个固定 LLM
- 某个音乐生成模型
- 某个 Plugin
- 某个 DAW
- 某个 Prompt Library

---

# 4. 产品目标

## G1. 让通用 LLM 可以按照专业音乐与声音工程方法工作

不能只依赖模型参数中的通用知识。

每个专业任务应有明确：

- 方法
- 适用条件
- 上下文
- 操作步骤
- 决策点
- 风险
- 替代方案
- 验证方式
- 何时升级给人

## G2. 将人类专业经验转换成机器可执行结构

知识不只进入 RAG。

必须可以形成：

- Workflow
- Pattern
- Technique
- Decision Model
- Constraint
- Validation
- Rule

## G3. 让 UI 从“理解系统模块”转向“完成专业目标”

用户不应先学习：

> Analysis / Job / Evidence / Version 分别是什么。

而应从：

> “我现在要完成什么？”

开始。

## G4. 用结构化 AI 交互替代大部分自然语言聊天

LLM 生成：

- FormSpec
- 推荐选项
- 预填值
- 候选方案
- 解释
- 风险

React 使用确定性组件渲染。

自然语言作为补充，而不是主要操作入口。

## G5. 将 Case Review 升级为 Rule Review

已知重复案例自动处理。

人负责：

- Novel Case
- High-risk Decision
- Exception
- Rule Proposal
- Harness Change

## G6. 建立持续演化但受治理的 Harness

Harness 可以更新，但不得自动把未经验证的新经验直接升级为生产规则。

---

# 5. 非目标

v1.5.0 明确不做：

## NG1. 不重新实现完整 DAW

Audio Platform 不与 Ableton、Logic、REAPER、Pro Tools 竞争时间线编辑器。

## NG2. 不把所有声音处理直接交给 LLM

LLM 负责专业推理与计划。

测量、DSP、MIR、音频生成、分析应继续由专业工具和模型完成。

## NG3. 不宣称存在统一的“正确音乐”

艺术创作中的：

- Convention
- Pattern
- Preference
- Creative Exception

不得错误转换成 Hard Rule。

## NG4. 不让 Harness 自动无审批升级生产版本

所有影响生产行为的 Harness 更新必须经过：

- provenance
- validation
- replay
- impact analysis
- approval

## NG5. 不在 v1.5.0 一次性覆盖所有音乐创作领域

P0/P1 优先：

- Recording
- Source Inspection
- Vocal Processing
- Mix Diagnosis
- Mixing
- Mastering
- Audio Repair
- Delivery QC

Composition / Arrangement / Sound Design 在基础 Harness 机制稳定后扩展。

## NG6. 不把知识库等同于 Harness

“文档 → chunk → embedding → RAG”只能作为知识检索能力，不能替代机器可执行 Harness。

---

# 6. 目标用户

## 6.1 Primary Persona

已经进行真实音乐/声音生产，但不是所有环节都达到专家水平的：

- 独立音乐制作人
- 中小型 Studio
- Audio Editor
- Producer
- Recording / Mix Assistant
- 音乐内容生产团队
- 内部运营人员

他们：

- 懂基本专业概念；
- 使用 DAW / Plugin / Audio Tool；
- 能判断结果，但不一定知道所有最佳实践；
- 不希望每一步都与 Chatbot 对话；
- 希望得到可靠的专业方法和候选方案。

## 6.2 Secondary Persona

高级专业人员：

- Mixing Engineer
- Mastering Engineer
- Sound Designer
- Music Producer

其主要价值不是让 AI 替代他们，而是：

- 固化自己的工作方法；
- 审核规则；
- 审核 Harness；
- 处理复杂例外；
- 将经验规模化给团队使用。

---

# 7. 核心 JTBD

## JTBD-01

当我处理一个声音问题时，

我希望系统知道专业人员通常如何观察、诊断和验证，

这样我不用依赖随机 Prompt 获得不稳定建议。

## JTBD-02

当我开始一个复杂生产任务时，

我希望系统根据当前工程状态自动准备专业 Workflow 和必要选项，

这样我只需要做真正重要的选择。

## JTBD-03

当类似问题不断重复出现时，

我希望系统能识别模式并提出规则，

这样我不需要逐条审核重复案例。

## JTBD-04

当新的专业知识出现时，

我希望系统能够吸收、验证和安全升级 Harness，

而不是重新手工修改大量 Prompt。

## JTBD-05

当 AI 做出专业建议时，

我希望知道：

- 使用了什么方法；
- 为什么；
- 有什么证据；
- 哪个 Harness 版本；
- 有哪些替代方案；
- 如何验证。

---

# 8. Domain Harness Model

## 8.1 核心 Harness Primitive

### Workflow

描述一个专业目标通常如何完成。

示例：

`lead_vocal_mixing`

### Technique

描述具体处理技术。

示例：

- De-essing
- Parallel Compression
- Dynamic EQ
- Spectral Repair

### Pattern

描述常见可复用专业或创作模式。

示例：

- Sparse Verse → Dense Chorus
- Tension → Release
- Foreground / Midground / Background
- Frequency Slotting

### Decision Model

描述专业人员如何根据观察结果选择下一步。

示例：

`perceived_harshness_diagnosis`

### Constraint

描述必须满足或不得违反的条件。

示例：

- delivery format constraint
- destructive processing constraint
- project policy

### Validation

描述如何判断执行结果是否达到目标。

### Checklist

描述人工或自动检查清单。

### Failure Mode

描述已知失败模式。

### Remediation

描述已知修复策略。

### Anti-pattern

描述应避免的处理方式。

### Example

保存经过验证的正例/反例或参考执行。

---

# 9. Harness Primitive 类型安全

必须区分：

| 类型 | 是否可直接自动执行 | 示例 |
|---|---:|---|
| Standard / Hard Constraint | 是 | 文件格式、technical limit |
| Rule | 条件满足后可以 | QC 条件 |
| Conditional Technique | 可以提出/执行 | 特定上下文下使用 Dynamic EQ |
| Heuristic | 默认仅建议 | 某类 masking 的处理经验 |
| Pattern | 生成候选方案 | Chorus energy pattern |
| Convention | 只作上下文参考 | genre convention |
| Preference | 项目/用户偏好 | dry vocal |
| Creative Exception | 必须保留 | 故意违反传统做法 |

禁止将 Heuristic / Pattern / Convention 自动升级为 Hard Rule。

---

# 10. Harness Schema

每个 Harness Primitive 至少包含：

```yaml
id:
kind:
name:
version:

goal:
scope:
applicability:
preconditions:

inputs:
observations:
procedure:
decision_points:

candidate_actions:
alternatives:

constraints:
risks:
anti_patterns:

validation:
escalation_conditions:

relationships:

sources:
provenance:
confidence:

status:
created_at:
updated_at:
```

对可执行 Harness 还需要：

```yaml
required_tools:
tool_capabilities:
input_schema:
output_schema:
execution_policy:
```

---

# 11. Harness 生命周期

统一状态机：

```text
DRAFT
  ↓
PROPOSED
  ↓
REVIEWED
  ↓
VALIDATED
  ↓
SHADOW
  ↓
ACTIVE
  ↓
DEPRECATED
```

## DRAFT

人工、Cairn 或 dx-service 新生成内容。

## PROPOSED

具备基本 provenance，可进入审核。

## REVIEWED

完成领域审核。

## VALIDATED

通过静态验证和 regression/replay。

## SHADOW

在真实任务上运行但不影响最终结果。

收集：

- would_apply
- would_reject
- would_escalate
- disagreement

## ACTIVE

允许生产使用。

## DEPRECATED

保留历史复现，但不进入新任务。

---

# 12. Harness Snapshot

每一次真正的 Audio Operation 必须 pin：

```text
Harness Snapshot ID
Harness Version
Knowledge Snapshot
Reasoning Proposal / Decision ID
Tool Version
Relevant RuleSet
```

保证：

- 可追溯
- 可复现
- 可比较
- 可回滚

不得在运行中的 Operation 隐式切换 Harness Version。

---

# 13. Cairn 集成

## 13.1 Cairn 定位

Cairn 是通用知识治理服务，不拥有 Audio Product Workflow。

Cairn 负责：

- source ingestion
- extraction
- concept
- assertion
- relationship
- provenance
- evidence
- confidence
- source version
- knowledge version
- conflict identification
- knowledge lifecycle

## 13.2 输入来源

允许：

- standards
- public professional documents
- academic papers
- textbooks where legally usable
- open course material
- DAW manuals
- plugin manuals
- open-source projects
- professional articles
- public interviews
- internal validated notes
- production evidence

必须保存：

- source
- version
- date
- license
- provenance
- extraction method
- confidence

## 13.3 Cairn 不负责

- Audio Workflow runtime
- Audio Rule execution
- UI
- Tool invocation
- Production operation

---

# 14. dx-service 集成

## 14.1 dx-service 定位

dx-service 是复杂推理服务。

它负责把 Knowledge 转换为更高层的：

- conditional method
- conflict resolution
- applicability condition
- generalized pattern
- causal hypothesis
- candidate rule
- candidate workflow revision

## 14.2 示例

输入：

```text
Source A:
Corrective EQ before compression.

Source B:
EQ after compression.

Source C:
Depends on purpose.
```

dx-service 输出：

```text
IF resonance affects compressor behaviour
THEN corrective EQ may precede compression

IF goal = tonal shaping
THEN EQ may follow compression

IF both are required
THEN pre-EQ + compression + post-EQ is a valid workflow
```

这类结果进入 Harness Proposal，而不是直接进入 ACTIVE Harness。

---

# 15. AI Runtime 集成

通用 LLM 调用遵守公共 AI Runtime 接入基线。

Audio Platform 提交：

```text
Goal
Current Audio Context
Harness Snapshot
Tool Availability
Evidence
Project Constraints
Expected Output Schema
```

AI Runtime 负责：

- model selection
- weak / strong model strategy
- multi-model collaboration
- critic
- judge
- consensus
- escalation

Audio Platform 不重复实现：

- Provider SDK orchestration
- model routing
- fallback
- critic/judge
- weak/strong mapping

## 15.1 边界

Audio Platform 仍然拥有：

- Audio Domain Harness
- Audio Task semantics
- Audio tool contracts
- Audio operation state
- Audio evidence
- Audio Rule
- Audio validation

音乐/音频生成模型、DSP 和专业分析工具保持 Adapter 边界；是否经过 AI Runtime 取决于公共 Runtime 后续 contract，不在 v1.5.0 强制扩展 AI Runtime 成“所有音频模型网关”。

---

# 16. Audio Platform 持续学习闭环

```text
Human Public Knowledge
        ↓
      Cairn
        ↓
Knowledge Assertions
        ↓
    dx-service
        ↓
Harness Proposal
        ↓
Static Validation
        ↓
Replay / Regression
        ↓
Human Review
        ↓
SHADOW
        ↓
ACTIVE Harness
        ↓
Audio Platform
        ↓
Real Production Evidence
        ↓
      Cairn
```

## 16.1 Production Evidence

现有 Evidence 能力扩展为记录：

- operation context
- harness version
- workflow chosen
- AI proposal
- human modification
- parameter changes
- tool calls
- validation result
- QC
- undo / rollback
- final outcome
- user decision
- exception

## 16.2 经验泛化

重复 Case 不直接生成 Rule。

必须经过：

```text
case aggregation
→ candidate pattern
→ context analysis
→ counter-example search
→ dx reasoning
→ proposed rule/pattern
→ replay
→ human approval
```

---

# 17. Goal-first UI

现有模块不删除，但一级信息架构调整为用户目标。

## 17.1 一级导航

### Workbench

“现在需要我做什么？”

展示：

- active work
- recommended next actions
- pending high-value decisions
- exceptions
- rule reviews
- recent failures

### Library

管理：

- Song
- Asset
- Version
- Reference
- Recording

### Production

展示作品生产状态：

```text
Intent
→ Source
→ Analysis
→ Production
→ Review
→ Master
→ Delivery
```

按实际项目类型裁剪。

### Review

统一处理：

- exceptional case
- high-risk decision
- Rule Proposal
- Harness Proposal
- disagreement
- validation failure

### Harness

管理：

- Workflows
- Techniques
- Patterns
- Decision Models
- Constraints
- Validations
- RuleSets
- Versions
- Sources
- Impact

### Operations

沉入工程运维能力：

- Jobs
- Activities
- Metrics
- Storage
- Benchmarks
- Diagnostics
- System Status

---

# 18. Dynamic Structured Form

## 18.1 目标

尽可能避免：

```text
AI:
你想怎么处理？
```

改为：

```text
AI 根据 Harness 和当前 Context
↓
生成结构化选择
↓
用户确认/修改
```

## 18.2 FormSpec

LLM 不允许直接生成 React / HTML。

LLM 只能生成受约束 FormSpec。

支持白名单组件：

- single_select
- multi_select
- toggle
- number
- range
- tag_picker
- asset_picker
- version_picker
- reference_picker
- waveform_region
- comparison
- decision_table
- text_short
- explanation
- risk_notice

## 18.3 Form Planner 输入

```text
Goal
Audio Context
Harness Snapshot
Workflow
Decision Model
Existing Rules
Project Preferences
Historical Decisions
```

## 18.4 Form Planner 输出

```text
FormSpec
Recommended Values
Alternatives
Reason
Risk
Missing Information
Validation Requirements
```

## 18.5 示例

用户选择：

> 处理主唱人声

系统可以直接预生成：

```text
目标
◉ 更自然
○ 更清晰
○ 更靠前
○ 更柔和
○ 风格化

检测到的候选问题
☑ Sibilance
☑ Dynamic inconsistency
☑ Low-mid buildup

建议流程
☑ Source cleanup
☑ Corrective EQ
☑ Compression
☑ De-essing
☑ Context validation

处理强度
◉ Conservative
○ Balanced
○ Aggressive
```

自然语言输入仍保留为“补充需求”，不是主要控制面。

---

# 19. Professional Decision Workflow

每次专业 Operation 使用统一执行逻辑：

```text
Goal
 ↓
Context acquisition
 ↓
Harness selection
 ↓
Observation
 ↓
Analysis
 ↓
Decision Model
 ↓
Candidate Plan
 ↓
Structured Human Confirmation
 ↓
Tool Execution
 ↓
Measurement / Comparison
 ↓
Validation
 ↓
Evidence
 ↓
Complete / Iterate / Escalate
```

禁止：

```text
User Prompt
→ LLM guess
→ destructive operation
```

---

# 20. Rule-first Review

## 20.1 问题

重复 Case 人工审核成本随数据量线性增长。

## 20.2 目标模型

```text
Known Case
→ Rule automatic handling

Ambiguous Case
→ LLM + Harness

Novel / High-risk Case
→ Human
```

## 20.3 Rule Proposal Pipeline

```text
Cases
 ↓
Cluster / Pattern Candidate
 ↓
Cairn Evidence
 ↓
dx-service Generalization
 ↓
Rule Proposal
 ↓
Conflict Check
 ↓
Impact Simulation
 ↓
Replay
 ↓
Human Review
 ↓
SHADOW
 ↓
ACTIVE
```

## 20.4 Rule Review UI

必须展示：

- Rule condition
- scope
- source
- evidence
- related Harness
- impacted objects
- historical replay
- disagreements
- exceptions
- risk
- conflicting rules
- suggested action

审核动作：

- Approve for Shadow
- Reject
- Modify
- Request More Evidence
- Merge
- Split
- Deprecate Existing Rule

---

# 21. 第一批 Domain Harness

L1 结论要求 v1.5.0 不从全音乐创作范围同时开始。

## P0/P1 Harness

### Source Inspection

- clipping
- noise
- silence
- phase
- headroom
- format
- sample rate
- obvious recording problems

### Vocal Processing

- cleanup
- comping context
- gain staging
- corrective EQ
- dynamics
- sibilance
- tonal shaping
- space
- automation
- context validation

### Mix Diagnosis

- harshness
- muddiness
- masking
- excessive dynamics
- low impact
- poor separation
- stereo issues
- vocal placement

### Mixing

- balance
- frequency
- dynamics
- spatial hierarchy
- bus processing
- automation
- reference comparison

### Mastering

- mix readiness
- tonal balance
- dynamics
- stereo
- limiting
- loudness
- translation
- delivery QC

### Audio Repair

- noise
- clicks
- hum
- clipping
- spectral artifact
- silence / dropout

### Delivery QC

- format
- channel
- sample rate
- loudness profile
- peak
- metadata
- missing assets

---

# 22. 第二阶段 Creative Harness

基础机制稳定后进入：

- Composition
- Arrangement
- Song Structure
- Melody
- Harmony
- Rhythm
- Instrumentation
- Sound Design
- Creative Production

创作 Harness 的默认输出必须是：

```text
Alternatives
+
Tradeoffs
+
Context
```

而不是唯一“正确答案”。

例如：

```text
Goal:
Increase Chorus Impact

Candidate Patterns:
1. Density Contrast
2. Register Expansion
3. Harmonic Release
4. Rhythmic Intensification
5. Stereo Expansion
6. Pre-chorus Subtraction
```

由用户或上层 Creative Decision 决定。

---

# 23. 与当前源码的迁移关系

v1.5.0 不重写现有平台。

## 23.1 继续复用

### Song / Library

作为 Domain Work 的基础实体。

### Asset

作为实际音频输入/输出载体。

### Analysis

作为 Observation / Measurement 来源。

### Version DAG

作为 Processing / Generation / Edit lineage。

### Job / Worker

作为异步执行基础。

### Evidence

扩展为 Harness Execution Evidence。

### QC

逐步迁移为 Harness Validation + Rule Evaluation。

### Eval

扩展用于 Harness Replay / Regression。

### Generation

作为 Harness 可调用的一类 Tool / Capability。

### Operations

继续保留为底层运行维护区域。

---

# 24. Application Architecture 原则

当前 v1.4 已经完成第一阶段：

- use-case extraction
- UoW
- scoped repository
- read model
- architecture tests

但 LibraryService 和 compatibility repository 仍较大。

v1.5.0 不进行一次性大重写。

采用 Strangler 方式：

```text
New Harness Use Case
→ explicit Port
→ scoped repository
→ UoW
```

新功能不得重新增加：

```text
service.repository.*
```

依赖。

ArtifactRepository 等已有 scoped repository 技术债应在相关功能触及时迁移。

---

# 25. v1.4.1 前置 Closure

进入 v1.5.0 主体开发前，完成：

## CLOSURE-01

修复 `CLAUDE.md` 与 Codex harness 测试冲突。

## CLOSURE-02

整理：

- active
- completed
- superseded

Exec Plan。

## CLOSURE-03

清理 README / ARCHITECTURE 中旧：

- Temporal
- multi-tenant
- public API

与当前 internal application profile 的混杂描述。

## CLOSURE-04

建立 clean source package 规则。

发布/审核包不得包含：

- `.env`
- `.venv`
- `node_modules`
- `runtime`
- `.git`
- local data
- secret

## CLOSURE-05

处理 Windows/Linux line-ending 导致的 dirty worktree。

---

# 26. Harness API

建议新增领域 API，不要求当前路径完全冻结。

```text
/api/harness
/api/harness/versions
/api/harness/workflows
/api/harness/techniques
/api/harness/patterns
/api/harness/decision-models
/api/harness/constraints
/api/harness/validations
/api/harness/rules
/api/harness/proposals
/api/harness/replays
```

Audio Operation：

```text
/api/audio-operations
/api/audio-operations/{id}/plan
/api/audio-operations/{id}/execute
/api/audio-operations/{id}/validate
/api/audio-operations/{id}/evidence
```

Structured Interaction：

```text
/api/forms/plan
/api/forms/{id}/submit
```

Review：

```text
/api/reviews
/api/reviews/rules
/api/reviews/harness
```

---

# 27. 新增核心数据对象

```text
HarnessPackage
HarnessVersion
HarnessSnapshot

Workflow
Technique
Pattern
DecisionModel
Constraint
ValidationPattern
Checklist
FailureMode
Remediation
AntiPattern

Rule
RuleSet
RuleVersion
RuleProposal
RuleException
RuleExecution
RuleImpact

FormDefinition
FormInstance
FormDecision

AudioOperation
AudioOperationPlan
AudioOperationStep

HarnessEvidence
HarnessProposal
HarnessReplay
HarnessValidation

KnowledgeBinding
ReasoningBinding
```

---

# 28. Harness Package

Harness Package 用于按专业领域组织 Primitive。

例如：

```text
audio.source-inspection
audio.vocal-production
audio.mix-diagnosis
audio.mixing
audio.mastering
audio.repair
audio.delivery-qc
music.arrangement
music.composition
```

支持依赖：

```text
audio.mastering
  depends_on:
    audio.measurement
    audio.delivery-qc
```

禁止循环依赖。

---

# 29. Harness 执行策略

每个 Operation 必须明确 execution mode：

### ADVISORY

仅输出建议。

### ASSISTED

系统生成 plan，人确认后执行。

### AUTO_WITH_GATES

已验证低风险步骤自动执行，在 Gate 处停下。

### RULE_AUTOMATED

完全由 ACTIVE Rule 处理。

默认新 Harness：

**ASSISTED**

不得默认 AUTO。

---

# 30. Validation Architecture

Harness 的验证分四层。

## V1. Schema Validation

结构是否符合 Harness Contract。

## V2. Static Domain Validation

- invalid relation
- impossible condition
- missing validation
- dangerous default
- inconsistent scope

## V3. Replay Validation

在历史 Evidence 上回放：

- task success
- disagreement
- regression
- unexpected impact

## V4. Shadow Validation

真实运行但不改变生产决策。

---

# 31. Harness Regression

必须建立固定 Regression Corpus。

至少包含：

- normal cases
- edge cases
- counter-examples
- previous failures
- human-overridden cases
- rule conflicts

每次 Harness Version 发布必须运行。

禁止因为新知识提升一个场景而静默破坏旧能力。

---

# 32. 人工审核模型

人工审核优先级：

```text
1. High-risk Decision
2. Harness Proposal
3. Rule Proposal
4. Exception
5. Novel Case
6. Ambiguous Case
```

正常 Case 不进入人工审核队列。

Workbench 应提供：

```text
Need Human Decision
```

而不是：

```text
All Pending Cases
```

---

# 33. 可解释性

每一个 AI Decision 至少可以回答：

1. 当前目标是什么？
2. 使用哪个 Harness？
3. 哪个 Workflow？
4. 哪个 Decision Model？
5. 为什么选择这个 Technique？
6. 使用了什么 Evidence？
7. 有什么 Alternative？
8. 有什么 Risk？
9. 如何 Validation？
10. 哪一步是 AI、Rule、Tool 或 Human 做出的？

不得只保存最终 Prompt 和 Answer。

---

# 34. Audit / Provenance

必须可以从最终音频结果追溯：

```text
Asset
→ Version
→ AudioOperation
→ Harness Snapshot
→ AI Runtime Operation
→ Tool Calls
→ Evidence
→ Human Decision
→ Rule
→ Source Knowledge
```

---

# 35. 知识版权与许可证治理

Cairn Source 必须保留：

- origin
- organization
- author where applicable
- version
- license
- access type
- citation
- derivative policy

禁止默认：

```text
所有教材 / 标准全文
→ chunk
→ 商业 RAG
```

对不允许复制传播的内容保存：

- derived structured knowledge
- citation
- reference location
- provenance

而不是非法复制全文。

---

# 36. 安全与生产约束

## S1

LLM 不允许生成任意代码并直接在音频运行环境执行。

## S2

FormSpec 使用白名单 Renderer。

## S3

destructive operation 必须：

- versioned
- reversible
- or explicitly gated

## S4

高风险 Harness 变更需要审批。

## S5

Harness ACTIVE 前必须 replay / shadow。

## S6

外部知识不得绕过 provenance。

---

# 37. UX 原则

## UX-01 Goal-first

从用户目标开始，而不是对象类型。

## UX-02 Progressive Disclosure

默认只展示当前决策必要信息。

专业参数可以展开。

## UX-03 Precomputed Choice

AI 尽量提前准备合理选项。

用户主要：

- accept
- modify
- compare
- reject

## UX-04 Explain on Demand

默认界面简洁。

用户需要时再展开：

- why
- evidence
- source
- alternatives

## UX-05 Context Preservation

用户不需要反复解释：

- 当前歌曲
- 当前版本
- 当前目标
- 当前 Harness
- 上一步选择

## UX-06 Human Controls Rules, not Repetition

重复操作通过 Rule / Workflow 自动化。

---

# 38. 成功指标

## 38.1 Primary Metrics

### Expert Intervention Rate

完成一个专业任务平均需要专家纠正多少次。

目标：

Harness 版本应显著低于 Generic LLM + Same Tools baseline。

### Task Success Rate

完整专业任务成功率。

### Invalid Action Rate

明显不专业、不适用或危险的操作比例。

### Human Review Load

每 100 个 Case 需要人工审核的数量。

### Time to Valid Outcome

从目标提出到通过 Validation 的时间。

---

# 39. Secondary Metrics

- Form completion rate
- Natural-language fallback rate
- AI recommendation acceptance rate
- Rule proposal approval rate
- Rule disagreement rate
- Harness regression rate
- Shadow → Active conversion rate
- knowledge provenance coverage
- evidence coverage
- rollback frequency

---

# 40. Product Kill Criteria

## KILL-01 Harness 无增益

如果：

```text
Generic LLM + Same Tools
```

和：

```text
LLM + Domain Harness + Same Tools
```

在 Expert Intervention、Invalid Action、Task Success 等指标上没有显著差异，

则不得继续扩大 Harness Corpus。

## KILL-02 维护成本过高

如果专业人员维护 Harness 的时间 ≥ Harness 节省的指导/审核时间，

产品价值假设失败。

## KILL-03 Regression 不可控

如果 Harness 更新经常导致旧能力退化，且 replay / shadow 无法稳定阻止，

则停止自动演化路径。

## KILL-04 Rule 化伤害创作

如果创作 Pattern 被系统错误固化成规则并导致明显同质化，

必须回退 Creative Harness automation。

---

# 41. v1.5.0 Scope

## P0 — Harness Foundation

必须完成：

- Harness Primitive Contract
- Harness Package
- Harness Version / Snapshot
- lifecycle
- provenance
- execution mode
- Harness API
- architecture boundary
- audit
- basic Harness Workbench
- AI Runtime structured operation integration
- FormSpec contract
- deterministic form renderer
- basic validation/replay framework

首个最小 Harness：

**Source Inspection + Delivery QC**

原因：

- 技术确定性高
- 测量证据强
- 容易建立 regression baseline

---

# 42. P1 — Professional Audio Harness

完成：

- Vocal Processing
- Mix Diagnosis
- Mixing
- Mastering
- Audio Repair

同时完成：

- Decision Model
- Technique
- Failure Mode
- Remediation
- Validation Pattern

UI 增加：

- Production Workbench
- suggested next action
- structured form
- compare / A-B
- professional explanation

---

# 43. P2 — Rule Intelligence & Knowledge Evolution

完成：

- RuleSet
- Rule Proposal
- Rule Review
- SHADOW
- Rule Replay
- impact simulation

Cairn 集成：

- knowledge binding
- provenance
- candidate updates

dx-service 集成：

- conflict reasoning
- conditional method
- pattern generalization
- rule proposal

建立：

```text
Production Evidence
→ Cairn
→ dx-service
→ Harness Proposal
→ Review
→ Active
```

闭环。

---

# 44. P3 — Creative Harness

条件：

P0–P2 的 Harness validation 证明有效。

进入：

- Arrangement
- Composition
- Sound Design
- Creative Production

重点 Primitive：

- Creative Pattern
- Tradeoff
- Alternative
- Convention
- Preference
- Creative Exception

禁止将 Creative Pattern 默认转换为 Rule。

---

# 45. Release Gates

## HARN-01

Harness schema 稳定且可版本化。

## HARN-02

Operation 可 pin Harness Snapshot。

## HARN-03

至少两个真实 Harness Package 运行成功。

## FORM-01

LLM 生成的 FormSpec 无法突破白名单 Renderer。

## FORM-02

主要 P0/P1 Workflow 不需要 Chat-only 才能完成。

## RULE-01

Rule lifecycle / shadow / replay 可用。

## KNOW-01

Cairn knowledge binding 具有完整 provenance。

## DX-01

dx-service 产生的 Proposal 不可直接 ACTIVE。

## EVID-01

每个 Harness Operation 有完整 Evidence Chain。

## REG-01

Harness version regression gate 可阻止已知回归。

## UX-01

用户可以从 Goal-first Workbench 完成核心任务，而不需要理解 Jobs / internal IDs。

---

# 46. Benchmark 设计

建立 Harness Benchmark：

```text
Baseline A:
Generic LLM

Baseline B:
Generic LLM + Tools

Candidate:
Generic LLM + Tools + Domain Harness
```

保持：

- 同模型
- 同工具
- 同输入
- 同测试集

比较：

- success
- intervention
- invalid actions
- execution steps
- validation
- latency/cost

才能证明 Harness 自身价值。

---

# 47. Hidden Validation 建议

虽然 Hidden Validation Pack 不属于本 PRD 的开发交付，但 v1.5.0 应提前为后续测试包保留要求：

- 不公开给执行模型的 professional counter-example；
- conflicting knowledge cases；
- deceptive simple cases；
- creative exceptions；
- invalid heuristic-as-rule cases；
- stale Harness version cases；
- provenance broken cases；
- replay regression cases；
- UI form injection cases；
- Rule shadow disagreement cases。

Task Pack 阶段应单独生成 Hidden Validation Pack。

---

# 48. 文档体系

v1.5.0 后建议权威文档结构：

```text
docs/
  product/
    PRD-v1.5.0.md

  architecture/
    domain-harness.md
    harness-runtime.md
    knowledge-evolution.md
    rule-intelligence.md
    structured-interaction.md

  domain/
    audio-harness-taxonomy.md
    harness-authoring-guide.md

  contracts/
    harness-schema.md
    form-spec.md
    rule-schema.md
    evidence-schema.md

  exec-plans/
    active/
    completed/
    superseded/

  validation/
    harness-benchmark.md
    release-gates.md
```

README / AGENTS 必须链接当前 authoritative documents。

---

# 49. 根目录文档要求

## README.md

应说明：

- 当前产品定位
- 当前稳定能力
- v1.5 Domain Harness
- local startup
- testing
- authoritative docs

## AGENTS.md

应说明：

- 当前架构边界
- 新功能不得直接绕过 Harness contract
- AI Runtime 接入要求
- Cairn / dx-service 边界
- architecture tests
- no compatibility-layer expansion

## CLAUDE.md

如果选择保留 Claude Code 支持：

- 与 AGENTS.md 一致
- 不应与 Codex harness 冲突

否则从 Codex distribution 移除。

---

# 50. 决策记录

## ADR Candidate 01

**Audio Platform owns Audio Domain Harness semantics; Cairn owns generic knowledge lifecycle.**

## ADR Candidate 02

**dx-service proposes reasoned methods but cannot activate Harness changes.**

## ADR Candidate 03

**LLM outputs FormSpec, not arbitrary UI code.**

## ADR Candidate 04

**Creative Patterns are not Rules by default.**

## ADR Candidate 05

**Harness Snapshot is immutable during an Audio Operation.**

## ADR Candidate 06

**Every ACTIVE Harness change requires replay validation.**

## ADR Candidate 07

**Production evidence is first-class feedback input.**

---

# 51. 产品边界总览

```text
                    ┌─────────────────────┐
                    │        Cairn        │
                    │ Knowledge Lifecycle │
                    │ Source / Provenance │
                    │ Assertion / Relation│
                    └──────────┬──────────┘
                               │
                               ↓
                    ┌─────────────────────┐
                    │     dx-service      │
                    │ Complex Reasoning   │
                    │ Generalization      │
                    │ Conflict / Proposal │
                    └──────────┬──────────┘
                               │
                               ↓
┌───────────────────────────────────────────────────────────┐
│                     Audio Platform                        │
│                                                           │
│              Music & Audio Domain Harness                 │
│                                                           │
│ Workflow │ Technique │ Pattern │ Decision │ Constraint    │
│ Validation │ Rule │ Failure │ Remediation │ Anti-pattern  │
│                                                           │
│     Goal-first UI / Form / Review / Evidence / Tools      │
└─────────────────────────────┬─────────────────────────────┘
                              │
                              ↓
                    ┌─────────────────────┐
                    │     AI Runtime      │
                    │   AI Operation      │
                    │ model / critic etc. │
                    └──────────┬──────────┘
                               │
                               ↓
                         General LLM
                               │
                               ↓
                  Audio Tools / Models / DSP
                               │
                               ↓
                         Production Result
                               │
                               ↓
                            Evidence
                               │
                               └──────────→ Cairn
```

---

# 52. 最终产品体验

目标体验不是：

```text
User
→ 打开 Chat
→ 描述问题
→ LLM 自由发挥
```

也不是：

```text
User
→ 打开十几个技术页面
→ 自己找 Analysis / Job / QC
```

而是：

```text
User:
“我要处理这段主唱。”

        ↓

Audio Platform:
读取当前 Song / Asset / Version / Analysis

        ↓

Domain Harness:
选择 Vocal Processing Workflow
加载 Decision Models / Constraints / Validation

        ↓

LLM:
基于当前 Context 生成候选方案

        ↓

UI:
展示结构化选项 + 推荐值 + 风险

        ↓

Human:
确认少量关键决策

        ↓

Tools:
执行

        ↓

Validation:
测量 / A-B / Context Check

        ↓

Evidence:
记录结果

        ↓

重复经验:
Cairn + dx-service

        ↓

Harness Proposal / Rule Proposal

        ↓

Human:
审核方法和规则，而不是无限审核案例
```

---

# 53. v1.5.0 Definition of Done

只有同时满足以下条件，才能定义 v1.5.0 完成：

1. Domain Harness 成为正式一等领域模型，而不是 Prompt 文档；
2. Harness 可执行、可版本化、可 Snapshot；
3. 至少 Source Inspection / Delivery QC 及两个以上专业 Audio Harness 能运行；
4. AI Runtime 按 Harness 执行结构化 AI Operation；
5. Dynamic Form 已在至少两个主要 Workflow 取代 Chat-first；
6. Rule Proposal → Replay → Shadow → Active 流程可工作；
7. Cairn 能为 Harness 提供带 provenance 的领域知识；
8. dx-service 能生成受控 Harness/Rule Proposal；
9. Harness 更新不能绕过人工批准与 regression；
10. Audio Operation 完整记录 Harness / Evidence / Rule / Human Decision；
11. Goal-first Workbench 可以完成核心操作；
12. Harness Benchmark 证明相较 Generic LLM + Same Tools 在至少一个主要质量指标上具有显著收益；
13. 当前 v1.4 的核心 Asset / Version / Job / Evidence / QC 能力无破坏性回归；
14. v1.4.1 Closure 中定义的发布和文档卫生问题完成。

---

# 54. 后续版本方向

## v1.5.x

重点打磨：

- Harness authoring
- domain coverage
- UI
- rule review
- evidence
- replay

## v1.6 / v2 Candidate

在数据证明成立后再考虑：

- Creative Harness expansion
- DAW deeper integration
- external Harness SDK
- professional Harness marketplace / package ecosystem
- organization-specific Harness
- producer-specific style / practice profile
- collaborative expert authoring

以上内容均不应在 v1.5.0 提前承诺。

---

# 55. 最终判断

Audio Platform v1.5.0 的任务不是“增加 AI 功能”。

它要完成的是产品基础范式的改变：

```text
Audio Tools Platform
        ↓
AI-assisted Audio Platform
        ↓
Domain-Harness-driven Audio Production Platform
```

系统的核心价值从：

> “可以调用多少音频模型和工具”

转向：

> **“能否把人类长期积累的音乐与声音工程专业方法转换为机器可执行、可验证、可持续演化的 Harness，让通用 LLM 在真实生产任务中表现得更像一个遵循专业方法工作的助手。”**

如果这个假设在 Benchmark 中成立，那么 Domain Harness 将成为 Audio Platform 最重要、最不依赖具体模型供应商、也最适合长期积累的核心资产。
