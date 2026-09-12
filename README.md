# Audio Platform

Audio Platform 是一个 AI-native Music & Audio Production Platform。核心不是聊天式音乐 Agent，
而是把音乐创作、录音、混音、母带和声音工程知识编码为可执行、可版本化、可验证、可演化的
**Music & Audio Domain Harness**，再通过类型化 Audio Capability 调用成熟音频工具和算法。

当前本地开发基准为 **v1.6.0 Standalone Audio Capability Baseline**。

## 默认运行形态

完整默认运行只要求：

- SQLite：主数据库与 durable job queue；
- local filesystem：媒体和 artifact 默认存储；
- FastAPI Ops API + React/Vite Ops Web；
- database-backed local executor / optional DB polling worker；
- FFmpeg/FFprobe：媒体 probe、转码、响度与基础 DSP。

不再要求 Redis/RQ。PostgreSQL、S3、Playwright、科学计算栈和 ML 音频模型都是可选增强。

## 已实现

- Asset / immutable Version / Operation / Evidence / provenance / timeline；
- Domain Harness Registry / Compiler / Resolver / immutable Snapshot / alias pinning；
- typed Rule/Form runtime、AI Runtime explicit port、Replay、Workbench；
- `audio-providers` Capability Registry；
- FFmpeg/FFprobe provider；
- 可选 SoundFile / NumPy / librosa / pyloudnorm / soxr / noisereduce / Torch / Torchaudio provider；
- Demucs / Basic Pitch / TorchCREPE / all-in-one / Essentia compatibility metadata；
- `audio-production`：AudioOperation、ContextSnapshot、ActionPlan、DecisionPacket、Executor；
- Source Inspection / Delivery QC / Mix Diagnosis / Mastering / Audio Repair / Vocal Processing / Mixing workflow；
- benchmark、governed evolution ports、Creative Harness foundation contracts；
- SQLite-first job recovery，PostgreSQL 保留为 optional backend。

## Monorepo

```text
packages/
  media-core
  audio-kernel
  audio-harness
  audio-providers
  audio-production
  adapters
verticals/
  burmese-music
apps/
  api
  cli
  ops-api
  ops-web
  worker
tools/
  eval-harness
```

## 开发

```bash
uv sync --locked
make test
make arch
make check
```

前端：

```bash
pnpm --dir apps/ops-web install --frozen-lockfile
pnpm --dir apps/ops-web test:run
pnpm --dir apps/ops-web build
```

SQLite Ops API：

```bash
uv run alembic -c alembic.ini upgrade head
uv run uvicorn audio_platform_ops_api.app:create_app --factory --host 127.0.0.1 --port 8000
```

真实浏览器 gate 是可选项；需要时安装 `browser` dependency group。

## 当前事实源

1. `docs/product/PRD-v1.6.0.md`
2. `docs/CURRENT_STATE.md`
3. `docs/implementation/v1.6/STATUS.md`
4. `docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md`
5. `docs/implementation/v1.6/LOCAL_TASK_PACK.md`
6. `ARCHITECTURE.md`

v1.5 文档保留用于 Harness P0 历史契约和测试证据，不再是当前实施状态来源。

## v1.6 Local Completion and Hidden Validation

The Local Completion Task Pack is part of this repository:

- `docs/implementation/v1.6/local-validation/`
- `scripts/validation/`
- `docs/development/prompts/V1.6-LOCAL-COMPLETION-AND-HIDDEN-VALIDATION-MASTER-PROMPT.md`

Hidden Validation remains an external package and must only be opened after LOCAL-16 is complete
and the implementation is frozen. Raw validation evidence belongs under
`runtime/v1.6-local-evidence/` and is not repository content.
