# Audio Platform · Codex 内网完整生产 App 优化升级方案

**Status:** ready for Codex execution  
**Target repository:** `audio-platform-codex`  
**Deployment mode:** company intranet only  
**Primary vertical:** Burmese Music  
**Architecture target:** internal production system, not public SaaS

> 本文取代此前仅围绕 Phase 0 Eval Workbench 的 UI 扩展思路。
> 当前目标不是建设对外 Creator SaaS，而是先把现有音频平台做成一个**公司内网可完整闭环使用的音乐生产与验证系统**。
>
> 已有基础设施直接作为正式依赖：
>
> - PostgreSQL 18：业务状态唯一真相；
> - Redis 8：异步任务执行、短期缓存、进度、锁与去重；
> - SeaweedFS：通过 S3-compatible API 提供对象存储；
> - 当前不引入 Temporal、第二套对象存储、SQLite、Public API、支付或完整 SaaS 账号体系。

---

## 1. 本轮升级目标

把当前 Codex-first scaffold 从：

```text
CLI + domain/kernel + eval harness
```

升级成：

```text
公司内部浏览器应用
      ↓
Ops Web
      ↓
Ops API
      ↓
Burmese Music Application Services
      ↓
┌──────────────┬───────────────┬────────────────┐
│ PostgreSQL18 │ Redis8 + RQ   │ SeaweedFS S3   │
│ business     │ execution     │ immutable blob │
└──────────────┴───────────────┴────────────────┘
      ↓
CPU / GPU workers + external providers
```

第一阶段完成定义：

> 公司内部人员可以只使用浏览器，把一首作品从导入/生成开始，经过分析、比较、版本修改、表演者交付、QC、混音/母带，一直到最终导出；日常业务不需要手工改数据库、不依赖人工组织文件目录、不要求通过 CLI 完成普通操作。

CLI 继续保留给：

- Codex；
- 开发调试；
- 批处理；
- 运维；
- 可重复实验。

---

## 2. 明确不做

本轮及内网第一阶段不得建设：

- `creator-web`；
- Public API；
- 用户公开注册；
- OAuth / MFA / password reset；
- 多租户；
- 支付与订阅；
- B2B 客户门户；
- 外部 Catalog marketplace；
- 邮件 / Push 通知系统；
- Kubernetes；
- API Gateway；
- 通用插件系统；
- 通用 Feature Flag 平台；
- Temporal；
- 第二套 S3/MinIO；
- Redis 作为领域真相；
- UI 中复制一套 domain/gate/diagnosis 逻辑。

**原则：业务流程要完整，SaaS 基础设施不需要完整。**

---

## 3. 已有基础设施的正式职责

### 3.1 PostgreSQL 18 —— 唯一业务真相

PostgreSQL 负责持久化所有需要长期一致性和审计的数据：

```text
Operator
Project / Song
TrackVersion
Asset metadata
VersionAsset
TransformOperation
OperationInput
Activity
AnalysisArtifact metadata
VersionArtifact
EvalSpec / EvalRun / Rating / GateResult refs
Evidence refs
GenerationRequest / GenerationResult refs
Job execution record
Performer
PerformanceOrder
QCReport
ProviderBinding
Calibration
AuditEvent
```

不得把以下状态只放 Redis：

- Song 当前工作版本；
- Job 最终状态；
- Eval rating；
- Evidence；
- QC 决策；
- Performer order；
- Provider binding；
- Asset metadata；
- Operation lineage。

### 3.2 Redis 8 —— 执行与短期状态

Redis 用于：

```text
RQ queues
job deduplication / execution locks
short-lived cache
job progress
worker heartbeat
temporary UI session state
short TTL rate/guard state
```

Redis **不是** PostgreSQL 的副本。

当 Redis 数据全部丢失时，系统必须满足：

> 不丢失作品、版本、Asset、Eval、Evidence、QC 与业务订单；最多丢失正在执行中的短期任务状态，需要从 PostgreSQL 恢复/重排。

### 3.3 SeaweedFS S3 —— 所有大型不可变 blob

SeaweedFS S3 作为正式 ObjectStorage backend。

业务代码只认识：

```text
ObjectStorage
S3ObjectStorage
```

不得在 domain/kernel 中出现：

```text
SeaweedFS
filer
volume server
```

这样以后即使换其他 S3-compatible backend，也不影响核心代码。

---

## 4. 目标 monorepo 结构

保持现有 Git monorepo，并新增/调整为：

```text
audio-platform/
├── apps/
│   ├── cli/
│   │
│   ├── ops-api/
│   │   ├── AGENTS.md
│   │   ├── pyproject.toml
│   │   └── src/ops_api/
│   │       ├── main.py
│   │       ├── config.py
│   │       ├── dependencies.py
│   │       ├── routes/
│   │       ├── schemas/
│   │       └── composition/
│   │
│   ├── worker/
│   │   ├── AGENTS.md
│   │   ├── pyproject.toml
│   │   └── src/audio_worker/
│   │       ├── queues.py
│   │       ├── tasks/
│   │       ├── runtime.py
│   │       └── recovery.py
│   │
│   └── ops-web/
│       ├── AGENTS.md
│       ├── package.json
│       └── src/
│           ├── app/
│           ├── api/
│           ├── features/
│           └── components/
│
├── packages/
│   ├── media-core/
│   ├── audio-kernel/
│   └── adapters/
│       └── src/adapters/
│           ├── storage/
│           │   └── s3.py
│           ├── redis/
│           ├── generation/
│           ├── llm/
│           └── tts/
│
├── verticals/
│   └── burmese-music/
│       └── src/burmese_music/
│           ├── domain/
│           ├── application/
│           │   ├── ports.py
│           │   ├── commands/
│           │   ├── queries/
│           │   └── services/
│           ├── persistence/
│           │   └── postgres/
│           ├── analysis/
│           ├── diagnosis.py
│           ├── qc/
│           └── services/
│
├── tools/
│   └── eval-harness/
├── eval/
├── adr/
├── docs/
└── tests/
```

### 4.1 为什么 Application Services 放在 vertical

不要创建抽象的：

```text
packages/application-core
```

当前真实业务就是 Burmese Music。

因此：

```text
CLI
Ops API
Worker
    ↓
burmese_music.application
```

三个入口必须复用同一批 use case。

例如：

```text
CreateSong
ImportAsset
GenerateDirections
AnalyzeVersion
RefineVersion
FinalizeVersion
PreparePerformanceOrder
SubmitReturnedPerformance
RunQC
ExportMaster
```

CLI、HTTP route、RQ task **不得各自重写业务流程**。

---

## 5. 新的依赖方向

保持并扩展已有边界：

```text
media_core
    ↑
audio_kernel
    ↑
burmese_music domain/application
    ↑
apps/cli
apps/ops-api
apps/worker

adapters ──> ports/contracts
```

关键规则：

1. `ops-web` 只通过 HTTP API 访问业务；
2. `ops-api` 只做 transport + composition；
3. `worker` 只负责执行 application command；
4. `application` 决定 use case；
5. domain 不知道 PostgreSQL、Redis、S3、FastAPI、RQ；
6. kernel 不知道 Song、Performer、Catalog；
7. Redis task payload 只传 ID / immutable references，不传大音频 blob。

---

## 6. PostgreSQL 持久化方案

### 6.1 技术

使用：

```text
SQLAlchemy 2.x
Alembic
PostgreSQL 18
```

不要自行实现 ORM。

### 6.2 Repository ports

在：

```text
verticals/burmese-music/.../application/ports.py
```

定义真实需要的 repository protocol，例如：

```text
SongRepository
VersionRepository
AssetRepository
OperationRepository
ArtifactRepository
JobRepository
EvalRepository
PerformerRepository
PerformanceOrderRepository
QCRepository
ProviderBindingRepository
AuditRepository
```

不要创建万能：

```text
GenericRepository[T]
```

直到第二个真实 repository 出现重复模式。

### 6.3 PostgreSQL tables 首批范围

第一批必须落库：

```text
operators
songs
track_versions
assets
version_assets
transform_operations
operation_inputs
activities
analysis_artifacts
version_artifacts
jobs
audit_events
```

Phase 0 Eval UI 同步落：

```text
eval_runs
eval_ratings
eval_objective_results
```

Phase 2 再加：

```text
performers
performance_orders
performance_segments
qc_reports
```

### 6.4 数据库约束必须真实表达不变量

不能只靠 Python 测试。

至少包括：

- UUID/ID 主键；
- `(operation_id, role, version_id)` 合法唯一性；
- `VersionAsset` role 唯一规则；
- content hash index；
- `(run_id, item_id, rater_id, metric)` unique；
- Job idempotency key unique；
- asset hash/search index；
- operation output version single producer；
- foreign key；
- 状态取值校验；
- 时间戳。

### 6.5 事务边界

Application Service 决定 transaction boundary。

例如：

```text
CreateTransformOperation
  begin
    insert operation
    insert operation_inputs
    insert output version
  commit
```

不能出现：

```text
HTTP route commit 一半
Worker 再补另一半
```

---

## 7. Redis 8 + RQ 任务执行层

### 7.1 为什么现在使用 RQ，而不是 Temporal

当前条件：

- 内网；
- 用户数量少；
- Python 单栈；
- Redis 已部署；
- 任务以音频计算和 provider 调用为主；
- 尚未证明需要复杂 durable orchestration。

因此第一版使用：

```text
RQ + Redis 8
```

但 PostgreSQL `jobs` 表仍是业务可观测真相。

Redis/RQ 只是 execution engine。

### 7.2 队列划分

不要所有任务一个队列。

建议：

```text
cpu-short
cpu-long
gpu-analysis
gpu-separation
external-generation
maintenance
```

根据真实机器再调整。

### 7.3 Job domain record

```text
JobRecord
  id
  job_type
  subject_type
  subject_id
  status
  idempotency_key
  queue_name
  rq_job_id
  progress
  attempt
  max_attempts
  requested_by
  created_at
  started_at
  finished_at
  error_code
  error_summary
```

状态：

```text
queued
running
succeeded
failed
cancelling
cancelled
```

### 7.4 Redis 不保存唯一业务结果

RQ result 可以缓存，但真实输出必须写入：

```text
PostgreSQL metadata
+
SeaweedFS blob
```

然后 Job 标记成功。

### 7.5 Idempotency

所有昂贵操作必须支持幂等：

```text
canonicalize(asset_hash, profile)
analyze(version, analyzer_profile)
separate(asset_hash, profile)
generate(request_hash)
waveform(asset_hash, waveform_profile)
```

使用：

```text
idempotency_key
+
PostgreSQL unique constraint
+
Redis short execution lock
```

Redis 锁只是避免重复并发；PostgreSQL 唯一约束负责最终正确性。

### 7.6 Progress

RQ worker 可以把短期进度写 Redis：

```text
job:{id}:progress
```

Ops API 读取并提供给 UI。

最终状态必须落 PostgreSQL。

### 7.7 Recovery

实现 `worker/recovery.py`：

系统启动或人工触发时：

1. 找 PostgreSQL 中长期 `running` 但无活 worker 的 job；
2. 标记为 recoverable/failed；
3. 根据 job type 和 idempotency 策略决定是否重新 enqueue；
4. 不允许自动重复外部付费 generation，除非能证明 request 幂等。

---

## 8. SeaweedFS S3 正式集成

### 8.1 ObjectStorage contract

保持：

```text
ObjectStorage
```

补全方法：

```text
put
get/open stream
head
exists
delete
copy
presign_get
presign_put
multipart lifecycle when supported
```

不要把 S3 SDK object 暴露进 domain。

### 8.2 配置

```text
S3_ENDPOINT
S3_ACCESS_KEY
S3_SECRET_KEY
S3_REGION
S3_ADDRESSING_STYLE
S3_BUCKET_INGESTION
S3_BUCKET_ASSETS
S3_BUCKET_ARTIFACTS
```

敏感字段不进 Git。

### 8.3 三类逻辑存储

#### ingestion

临时：

```text
ingestion/
```

用于：

- 浏览器上传；
- reference audio；
- provider 原始下载；
- performer 回传。

不能被长期 Version 直接引用。

#### assets

长期：

```text
assets/
```

例如：

```text
canonical audio
master
preview
stems
vocals
guide vocal
provider output
```

#### artifacts

计算产物：

```text
artifacts/
```

例如：

```text
waveform peaks
structure
f0
alignment
separation artifacts
fingerprint payload
QC evidence blobs
```

### 8.4 对象 key

不要以业务文件名为真相：

```text
song-1-final-new-v3.wav
```

采用内容寻址优先：

```text
assets/sha256/ab/cd/<hash>
artifacts/sha256/ef/01/<hash>
```

文件名、用户显示名和 role 存 PostgreSQL。

### 8.5 Browser upload

Codex 必须先对现有 SeaweedFS S3 gateway 做一个真实 spike：

- presigned PUT；
- multipart；
- Range GET；
- abort multipart；
- content-length / hash 行为。

若部署支持，浏览器直接上传 SeaweedFS：

```text
ops-web
  ↓ request upload session
ops-api
  ↓ presigned/multipart info
ops-web
  ↓ direct upload
SeaweedFS
  ↓ complete
ops-api
```

不要让 FastAPI 代理所有大 WAV 数据。

若现网 gateway 某能力不可用，才 fallback 到 streaming upload。

---

## 9. Asset ingestion pipeline

完整路径：

```text
Browser upload
  ↓
ingestion object
  ↓
AssetUpload record
  ↓
RQ canonicalize job
  ↓
probe / validate / decode
  ↓
CanonicalAudio 48k
  ↓
content hash
  ↓
SeaweedFS assets
  ↓
Asset + VersionAsset
  ↓
waveform job
```

必须验证：

- 文件完整；
- MIME/format 与实际内容一致；
- decoder error；
- duration；
- channel count；
- sample rate；
- hash；
- canonical sample timeline。

UI 不能提交服务器任意 filesystem path。

---

## 10. Ops Web 重新定位：内部主应用

此前 `ops-web` 只是 Eval Workbench。

现在明确：

> `ops-web` 是 Phase 0–2 的唯一主要业务 UI。

### 10.1 页面结构

```text
/
/dashboard

/projects
/projects/:songId
/projects/:songId/versions/:versionId

/generation
/analysis/:assetId
/assets/:assetId

/eval
/eval/:runId
/benchmarks
/evidence/:id

/jobs
/jobs/:id

/performers                Phase 2
/performance-orders        Phase 2
/qc                        Phase 2

/system/providers
/system/models
/system/storage
/system/health
```

不要创建：

```text
creator-web
```

### 10.2 Dashboard

显示：

- 当前 Phase；
- 正在处理的作品；
- running/queued/failed jobs；
- provider health；
- storage health；
- Eval blockers；
- QC pending；
- 最新失败任务。

### 10.3 Project / Song 页面

必须能够看到：

```text
Song
├ current version
├ version DAG
├ assets
├ operations
├ analysis status
├ diagnosis
├ generation history
└ performance/QC status
```

### 10.4 Version DAG UI

不要做 DAW。

只做可读 graph/timeline：

```text
v1
 ├─ refine → v2
 │            ├─ mix → v4
 │            └─ alt → v5
 └─ regenerate → v3
```

用户点击 version 可切换试听、artifact、diagnosis。

### 10.5 Generation 页面

内部人员可以：

- 输入 prompt/方向；
- 选择 provider/profile；
- 创建 1–3 个 candidate；
- 查看费用/延迟估计；
- enqueue；
- 实时看 job 状态；
- 候选完成后 A/B/C 试听；
- 选择哪个成为 active version。

不自动将 provider response 当最终 version；必须经过 application service 建立 provenance/operation/version。

### 10.6 Jobs 页面

这是内部 App 的一级页面，不是 debug 附件。

显示：

```text
running
queued
failed
succeeded
cancelled
```

支持：

- retry；
- cancel；
- 查看错误；
- 跳到 subject；
- 查看 worker/queue；
- 查看 attempts；
- 查看 provider request id；
- 查看 cost record。

### 10.7 System Providers

显示：

```text
Generation Providers
Separation Profiles
F0 Estimators
Alignment Providers
TTS/Clone Providers
```

每个 binding 显示：

- enabled；
- model/checkpoint；
- Evidence；
- benchmark；
- latest success/error；
- typical latency；
- 当前生产 profile。

### 10.8 System Storage

显示 SeaweedFS S3：

- endpoint health；
- bucket health；
- asset count；
- object size；
- ingestion pending；
- orphan metadata；
- orphan blob；
- cleanup backlog。

提供维护动作：

```text
scan orphans
cleanup expired ingestion
verify asset hash
```

维护动作必须产生 AuditEvent。

---

## 11. Ops API：内部正式 Application API

现在不再把它定义成一次性的 Eval API。

它是公司内网正式 UI backend，但仍不等同 Public API。

### 11.1 规则

- FastAPI；
- OpenAPI source of truth；
- Pydantic 只是 transport DTO；
- 不复制 domain logic；
- 调用 `burmese_music.application`；
- 所有写请求关联 operator；
- 所有长任务返回 Job ID；
- 所有大 blob 通过 SeaweedFS；
- 不返回 provider secrets。

### 11.2 API 分组

```text
/api/status
/api/operators

/api/songs
/api/versions
/api/assets
/api/operations
/api/activities

/api/generation
/api/analysis
/api/diagnosis

/api/jobs

/api/eval
/api/evidence
/api/benchmarks

/api/performers              Phase 2
/api/performance-orders      Phase 2
/api/qc                      Phase 2

/api/system/providers
/api/system/storage
/api/system/health
```

---

## 12. 内部身份，不做完整 Auth

公司内网不需要完整账号平台，但必须保留“是谁做的”。

### 12.1 Operator

```text
Operator
  id
  display_name
  role
  active
```

角色第一版：

```text
operator
reviewer
admin
```

Phase 2 可加：

```text
performer_manager
qc_reviewer
```

### 12.2 访问保护

第一版：

```text
OPS_ACCESS_TOKEN
+
operator session
```

访问内网页面需要 token/session。

无需：

- password hash；
- password reset；
- OAuth；
- MFA。

### 12.3 Audit

所有以下操作记录 operator：

- 创建/删除/切换 active version；
- retry/cancel job；
- Eval rating；
- QC decision；
- Provider enable/disable；
- Calibration change；
- storage maintenance；
- performance order decision。

---

## 13. Eval：从文件 harness 接入正式 App

现有 `eval-harness` 仍然是 gate 计算唯一真相。

PostgreSQL 保存：

- run identity；
- rater submissions；
- objective results；
- result refs。

Git 保存：

```text
versioned EvalSpec
versioned manifest
```

大型音频放 SeaweedFS。

正确数据流：

```text
Git EvalSpec/Manifest
      +
PostgreSQL ratings/objectives
      ↓
eval-harness
      ↓
GateResult
      ↓
Evidence
      ↓
PostgreSQL ref + immutable artifact
```

UI 没有：

```text
POST /pass
```

---

## 14. Analysis 与 Artifact pipeline

### 14.1 Analyzer task

```text
AnalyzeVersion(version_id, profile)
```

拆成可缓存 activity：

```text
canonical audio
  ├─ loudness
  ├─ structure
  ├─ separation if needed
  ├─ mix metrics
  └─ fingerprint builder
```

每个 AnalysisArtifact：

- cache key；
- producer；
- model/checkpoint；
- parameters；
- preprocessing version；
- blob hash；
- canonical timeline mapping。

### 14.2 Waveform

CanonicalAudio 完成后异步生成 waveform peaks。

Ops Web 打开项目时：

1. 先读 peaks；
2. waveform 立即展示；
3. 用户播放时才 Range GET 音频。

不要每次 UI 打开现场解析 WAV。

---

## 15. Phase 1.5：内部生产 workflow

从这一步开始系统必须能完整做：

```text
Create Song
↓
Import / Generate
↓
Create Version
↓
Canonicalize
↓
Analyze
↓
Diagnosis
↓
Compare versions
↓
Refine / Generate alternate
↓
Select active version
↓
Finalize
↓
Export
```

### 15.1 不用 Temporal

这些步骤由：

```text
Application services
+
PostgreSQL state
+
RQ jobs
```

组织。

不要写一个新的通用 workflow engine。

如果某个流程需要连续多个 job：

Application Service 显式 enqueue 下一步，或者使用简单 pipeline coordinator。

当代码开始出现以下信号时再开 ADR 重新评估 Temporal：

- 大量跨小时 DAG；
- 复杂 compensation；
- 任务状态恢复代码重复；
- provider workflow 频繁分支；
- 人工 signal 与机器流程深度交错。

---

## 16. Phase 2：表演者与 QC

Phase 0/1 验证通过后再实现。

### 16.1 Performer

UI：

```text
/performers
```

记录：

- 名称；
- 音域；
- 语言；
- 采集状态；
- 可用表演来源；
- 备注；
- 当前档期（第一版可简单文本/状态）。

### 16.2 PerformanceOrder

```text
/performance-orders
```

支持：

- human / clone / tts recommendation；
- human confirmation；
- segment assignments；
- delivery package；
- returned recording upload；
- status；
- QC。

### 16.3 QC

```text
/qc
```

统一工作台：

- waveform；
- reference/guide；
- measurement；
- failed checks；
- reviewer decision；
- repair/re-record action。

机器只给 technical gate/recommendation；最终需要听觉判断的项目继续由人确认。

---

## 17. 内部版完成后的 Phase 2.5

新增明确阶段：

# Phase 2.5 — Internal Production Hardening

目标：

> 使用系统真实生产 20–100 首歌曲。

不得因为“功能都写完了”跳过。

需要记录：

- 每首完成时长；
- 每阶段人力时间；
- generation cost；
- GPU/CPU cost；
- job failure；
- provider failure；
- repeat/retry；
- QC reject；
- session waste；
- UI friction；
- 手工绕过系统的次数。

最重要的指标：

```text
manual_escape_count
```

即：

> 员工为了完成作品，不得不离开系统，手工改文件、手工复制 JSON、手工跑 CLI 或直接改数据库的次数。

Phase 2.5 的目标是把这个数压到接近 0。

完成 20–100 首后，再决定：

- 是否需要 Temporal；
- 是否需要 Creator Web；
- 是否需要外部 Auth；
- 是否需要 payment；
- 哪些内部 UI 可以被简化成最终用户流程。

---

## 18. 配置与环境

### 18.1 外部基础设施配置（本次升级唯一运行入口）

本次升级使用已经运行的外部 Docker Compose 项目，不读取、复制或修改仓库内
`infra/compose.yaml` 的服务定义。权威配置位于：

```text
D:/Data/Docker/citylink/v2/docker-compose.yml
D:/Data/Docker/citylink/v2/.env
```

外部 Compose 项目名为 `v2`，当前提供：

- PostgreSQL 18：`localhost:5432`；
- Redis 8：`localhost:6379`；
- SeaweedFS：S3 `localhost:8333`，Filer `localhost:8888`，Master `localhost:9333`。

`.env` 只由外部 Compose/宿主环境读取，密钥值不得复制到仓库、测试结果或日志。
升级任务只允许对这些已运行容器做明确的、只读的健康检查；不得执行 `down`、
`down -v`、删除容器/卷、重建服务或修改外部配置。若外部配置、项目名或资源
allowlist 发生变化，必须先更新并重新接受 HCD-08。

仓库内 `infra/compose.yaml` 仅保留为历史 Phase 2 脚手架参考，不是内部 App
升级的配置源，也不是升级任务的写入目标。

增加 typed settings：

```text
DATABASE_URL
REDIS_URL

S3_ENDPOINT
S3_ACCESS_KEY
S3_SECRET_KEY
S3_REGION
S3_BUCKET_INGESTION
S3_BUCKET_ASSETS
S3_BUCKET_ARTIFACTS

OPS_ACCESS_TOKEN

GENERATION_PROVIDER_*
LLM_PROVIDER_*
TTS_PROVIDER_*
```

要求：

- secrets 不进 Git；
- 启动时 fail-fast；
- `/system/health` 不返回 secret；
- config snapshot 可以记录非敏感版本信息用于 provenance。

---

## 19. Health / Observability 最小实现

内部系统也必须可维护。

### 19.1 Health

```text
GET /api/system/health
```

检查：

- PostgreSQL；
- Redis；
- SeaweedFS S3；
- worker heartbeat；
- provider reachability（可区分 live check 与 cached health）。

基础设施检查连接上述外部服务；健康检查不得隐式启动仓库 Compose，也不得把
`infra/compose.yaml` 的端口、凭据或服务定义当作运行时事实。

### 19.2 Structured logs

日志统一附带：

```text
request_id
operator_id
song_id
version_id
job_id
operation_id
provider_request_id
```

### 19.3 第一版不需要完整 observability stack

暂不强制：

- OpenTelemetry collector；
- Prometheus/Grafana；
- Sentry SaaS。

但代码必须使用结构化 logging，让以后能接。

---

## 20. 数据删除与 orphan maintenance

对象存储 + DB 很容易产生 orphan。

必须从第一版定义：

### Metadata orphan

PostgreSQL 指向不存在的 S3 object。

### Blob orphan

S3 object 无任何 DB ref。

维护 job：

```text
scan_asset_integrity
scan_orphan_blobs
cleanup_ingestion
```

所有 delete：

1. 标记数据库状态；
2. 执行 blob delete；
3. 写 AuditEvent；
4. 可重试。

不要在 HTTP route 中直接：

```text
DELETE DB row
DELETE S3 object
```

然后祈祷两个都成功。

---

## 21. Frontend 技术栈

保持之前决定：

```text
React
TypeScript
Vite
TanStack Query
TanStack Router 或 React Router（二选一）
wavesurfer.js
React Hook Form
Zod
Vitest
React Testing Library
Playwright（少量核心 E2E）
pnpm workspace
```

### Frontend state

Server truth：TanStack Query。

Local only：

- playback；
- selection；
- form draft；
- panel state。

不得把完整 Song/Job/Gate 复制成第二套长期 store。

---

## 22. Codex 必须新增的 ADR

在编码前新增：

```text
0016-internal-production-app.md
0017-postgres-persistence.md
0018-redis-rq-execution.md
0019-seaweedfs-s3-storage.md
0020-internal-operator-identity.md
```

### ADR-0016

记录：

- 初期只公司内网；
- ops-web 是内部主 App；
- 不创建 creator-web；
- 不建设 SaaS auth/payment。

### ADR-0017

记录：

- PostgreSQL 18 是 business truth；
- SQLAlchemy/Alembic；
- transaction boundary；
- Redis 不保存唯一业务事实。

### ADR-0018

记录：

- Redis 8 + RQ；
- Postgres JobRecord + Redis execution；
- 为什么现在不使用 Temporal；
- 何时重新评估 Temporal。

### ADR-0019

记录：

- SeaweedFS via S3 API；
- generic S3ObjectStorage；
- logical ingestion/assets/artifacts；
- content-addressed key；
- browser multipart spike。

### ADR-0020

记录：

- intranet access；
- OPS token；
- Operator identity；
- AuditEvent；
- 为什么不做 full auth。

---

## 23. Scoped AGENTS.md 更新

### Root AGENTS

写明当前目标：

```text
Internal Production App
not public SaaS
```

当前基础设施：

```text
PostgreSQL 18
Redis 8
SeaweedFS S3
```

### apps/ops-api/AGENTS.md

必须写：

- thin transport/composition；
- no domain duplication；
- long task -> Job；
- large blob -> S3；
- writes require operator；
- no public SaaS features。

### apps/worker/AGENTS.md

- task receives IDs, not giant payloads；
- idempotent；
- writes outputs before marking success；
- respect canonical timeline；
- external paid generation retry must be explicit；
- no business decision inside worker。

### apps/ops-web/AGENTS.md

- internal main app；
- backend/domain decide；
- no optimistic job/gate success；
- canonical sample persistence；
- low-bandwidth waveform first；
- no creator/payments/auth expansion。

### persistence AGENTS

- PostgreSQL source of truth；
- migrations required；
- no schema change without migration/test；
- DB constraints mirror invariants。

---

## 24. 新 Execution Plans

建议把工作拆成以下 active/completed plans，而不是让 Codex 一次写完整系统。

### 0002 — Intranet Infrastructure Integration

```text
PostgreSQL
Redis/RQ
SeaweedFS S3
health checks
settings
migrations
integration spike
```

### 0003 — Ops App Foundation

```text
ops-api
ops-web
operator identity
OpenAPI -> TS generation
dashboard
```

### 0004 — Asset Ingestion + Job System

```text
browser upload
SeaweedFS
canonicalize
waveform
jobs UI
recovery
```

### 0005 — Internal Song Production Flow

```text
Song
Version DAG
generation
analysis
diagnosis
version selection
export
```

### 0006 — Performer + QC

Phase 2 gate 后才启动。

### 0007 — Internal Production Hardening

20–100 songs。

---

## 25. Codex 实施顺序

严格按顺序，不允许并行铺开未来模块。

### Upgrade-0 — 文档和环境契约

- [ ] 更新 `AGENTS.md`
- [ ] 更新 `ARCHITECTURE.md`
- [ ] 更新 phase boundaries
- [ ] 新增 ADR-0016~0020
- [ ] 创建 plan 0002
- [ ] typed settings
- [ ] infrastructure health CLI spike

**Gate:** Codex 可以在不写业务 UI 的情况下验证 Postgres/Redis/S3 connectivity。

### Upgrade-1 — PostgreSQL persistence

- [ ] SQLAlchemy/Alembic
- [ ] 首批 schema
- [ ] repository ports
- [ ] Postgres implementations
- [ ] transaction tests
- [ ] migration tests
- [ ] constraints tests

**Gate:** Song/Version/Asset/Operation/Job 可持久化并重启恢复。

### Upgrade-2 — Redis/RQ execution

- [ ] queue config
- [ ] worker package
- [ ] JobRecord
- [ ] enqueue service
- [ ] progress
- [ ] retry/cancel
- [ ] recovery
- [ ] idempotency

**Gate:** Redis flush 后，业务数据不丢；可从 PostgreSQL 识别并恢复失败/running jobs。

### Upgrade-3 — SeaweedFS S3

- [ ] S3 adapter
- [ ] live compatibility spike
- [ ] upload/download/head/delete
- [ ] presign/multipart spike
- [ ] content hashing
- [ ] ingestion/assets/artifacts policy
- [ ] orphan scanner

**Gate:** 一个真实 WAV 从浏览器/CLI 进入 ingestion，最终变成 canonical Asset，且数据库和 SeaweedFS 可相互校验。

### Upgrade-4 — Ops API/Web foundation

- [ ] FastAPI app
- [ ] React/Vite app
- [ ] Operator identity
- [ ] OpenAPI TS generation
- [ ] dashboard
- [ ] health
- [ ] jobs page
- [ ] asset inspector

**Gate:** 非开发人员只用浏览器可以上传音频、看到 job、看到 canonical asset 和 waveform。

### Upgrade-5 — Eval/Analysis UI

- [ ] existing eval-harness integration
- [ ] eval workbench
- [ ] benchmark view
- [ ] evidence view
- [ ] analysis inspector

**Gate:** Phase 0 母语评审完全不依赖 CLI。

### Upgrade-6 — Internal Song Production

- [ ] project/song UI
- [ ] version DAG UI
- [ ] generation
- [ ] analysis
- [ ] diagnosis
- [ ] comparison
- [ ] refinement
- [ ] finalize/export

**Gate:** 内部人员完成一首从 idea/import 到 final export 的作品，不直接改 DB/文件。

### Upgrade-7 — Performer/QC

只在对应 Phase gate 通过后启动。

### Upgrade-8 — 20–100 song hardening

不新增大功能；只处理真实生产阻塞、可靠性和 UI friction。

---

## 26. 测试策略

### Unit

继续现有 architecture/invariant regression tests。

### PostgreSQL integration

真实 PostgreSQL 测：

- migrations；
- constraints；
- transaction；
- concurrency；
- `SKIP LOCKED`/job acquisition if used；
- repository behavior。

不要用 SQLite 替代 PostgreSQL integration。

### Redis integration

真实 Redis 测：

- enqueue；
- duplicate guard；
- progress；
- cancel；
- retry；
- Redis loss recovery path。

### SeaweedFS integration

对真实测试 bucket：

- put/get/head；
- range；
- delete；
- presigned behavior；
- multipart behavior；
- abort；
- hash verify。

### Frontend

保留 Vitest + Playwright 核心流程。

### E2E 必须增加

#### E2E-1: Upload -> Canonical

```text
upload WAV
-> job queued
-> job success
-> Asset exists
-> Seaweed object exists
-> waveform displays
```

#### E2E-2: Generation -> Version

```text
create generation
-> job
-> provider result
-> immutable Asset
-> Operation
-> TrackVersion
-> select active
```

#### E2E-3: Eval false-green

已有规则继续保持。

#### E2E-4: Redis recovery

```text
job running
-> simulate Redis client/connection execution loss (do not restart the external Redis container)
-> local worker/application requeue and recovery (Redis container remains running)
-> Postgres business record preserved
-> safe requeue or explicit failed state
```

---

## 27. 完成标准

这一升级方案完成，必须满足：

### Infrastructure

- [ ] PostgreSQL 18 正式持久化业务状态
- [ ] Redis 8 正式承担 RQ execution
- [ ] SeaweedFS S3 正式承担 blob storage
- [ ] 没有 SQLite production path
- [ ] 没有 MinIO/第二套 object store
- [ ] 没有 Temporal

### Application

- [ ] Ops Web 是内部主入口
- [ ] Ops API 与 CLI 共享 application service
- [ ] worker 不复制业务决策
- [ ] 长任务均返回 Job
- [ ] Job 可重试/取消/审计

### Data

- [ ] DB metadata 与 S3 blob 可相互校验
- [ ] Redis 清空不导致业务数据丢失
- [ ] Asset content hash 稳定
- [ ] Version/Operation lineage 可查询
- [ ] Eval/Evidence 不被 UI 绕过

### Internal usability

- [ ] 上传不需要 CLI
- [ ] 分析不需要 CLI
- [ ] Eval 不需要 CLI
- [ ] generation 不需要 CLI
- [ ] 版本选择不需要 CLI
- [ ] jobs/retry 不需要 CLI
- [ ] 最终导出不需要 CLI

### Scope discipline

- [ ] 无 Creator Web
- [ ] 无 Public API
- [ ] 无 Payment
- [ ] 无 SaaS Auth
- [ ] 无 multi-tenant
- [ ] 无 speculative second vertical

---

## 28. 给 Codex 的启动 Prompt

```text
Read the root AGENTS.md, ARCHITECTURE.md, docs/PLANS.md, all scoped AGENTS.md files
relevant to the work, the current Phase-0 plan, and CODEX-INTERNAL-APP-UPGRADE.md.

The deployment target is company intranet only.
Use the already-running external Compose project `v2` from
`D:/Data/Docker/citylink/v2/docker-compose.yml` and its sibling `.env` as the only
infrastructure configuration. Do not read, copy, modify, start, stop, recreate, or
remove services from the repository's `infra/compose.yaml`; it is a legacy scaffold,
not the runtime source. All Docker checks must be read-only and scoped to project `v2`.
Existing infrastructure is PostgreSQL 18, Redis 8, and SeaweedFS exposed through an
S3-compatible API. Treat these as the production dependencies for the internal app.
Do not introduce SQLite, MinIO, another object store, Temporal, a public API,
creator-web, payments, subscriptions, multi-tenancy, or a full SaaS authentication stack.

The goal is an internal production application:
Ops Web -> Ops API -> Burmese Music application services -> PostgreSQL / Redis-RQ /
SeaweedFS S3 -> CPU/GPU workers/providers.

PostgreSQL is the only business-state source of truth.
Redis is execution/cache/lock/progress only.
SeaweedFS stores immutable large blobs through the generic S3 ObjectStorage adapter.
CLI, Ops API and Worker must reuse the same application services and must not duplicate
business logic.

Before coding, update the architecture documents and create ADR-0016 through ADR-0020
plus execution plan 0002. Then implement strictly in Upgrade-0 -> Upgrade-1 -> ... order.
Do not start future phases before the current gate passes.

For the SeaweedFS integration, run a real compatibility spike against the deployed S3
gateway before assuming presigned multipart behavior. Record the observed capabilities
as tests/configuration, not as undocumented assumptions.

Every expensive operation must have a PostgreSQL JobRecord and idempotency key.
RQ/Redis execution data may disappear without losing business truth. External paid
generation must never be blindly retried.

Large audio must never be passed through Redis task payloads. Pass IDs/hashes and use
SeaweedFS. Canonical timeline invariants and existing eval/evidence false-green guards
remain mandatory.

Update the active execution plan after every milestone with completed work, discoveries,
blockers, migrations and validation results. Run targeted tests while iterating and the
full repository check before reporting a milestone complete.
```

---

## 29. 最终架构边界

完成后，第一阶段只保留两个正式用户入口：

```text
Ops Web
  人工业务、评审、制作、QC、运维

CLI
  Codex、开发、批处理、诊断
```

服务端：

```text
Ops API
  transport / composition

Burmese Music Application
  use cases / transaction boundaries

Worker
  asynchronous execution
```

基础设施：

```text
PostgreSQL 18 = business truth
Redis 8       = RQ + cache + progress + execution locks
SeaweedFS S3  = immutable audio/artifact storage
```

**冻结原则：先把内部生产跑通 20–100 首，再决定是否建设对外产品。**
