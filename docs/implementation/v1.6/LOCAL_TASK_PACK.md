# v1.6 Local Validation & Optional Provider Task Pack

这些任务需要联网、GPU/模型权重、系统服务、浏览器或明确许可证决策，因此没有在当前离线容器伪造为完成。
完成后把 `runtime/v1.6-local-evidence/` 整包返回即可。

## LOCAL-00 — Locked dependency + static verification

**Goal:** 确认正式开发机能从 `uv.lock` 重建环境并通过静态 gate。

```bash
uv sync --locked --group dev
uv lock --check
uv run ruff check .
uv run ruff format --check .
uv run pyright packages verticals tools apps
uv run pytest -q
```

**Pass:** 全部 exit 0。保存命令输出、Python/uv 版本、`git rev-parse HEAD`。

## LOCAL-01 — Frontend toolchain

```bash
cd apps/ops-web
pnpm install --frozen-lockfile
pnpm test:run
pnpm build
pnpm api:check
```

**Pass:** Vitest/build/OpenAPI client drift 全部通过。

## LOCAL-02 — Optional PostgreSQL backend

准备 throwaway PostgreSQL database，并安装 psycopg（不要让它成为默认 runtime dependency）。

```bash
export AUDIO_PLATFORM_TEST_DATABASE_URL='postgresql+psycopg://...'
export AUDIO_PLATFORM_P003_TEST_DATABASE_URL="$AUDIO_PLATFORM_TEST_DATABASE_URL"
uv run pytest tests/internal_app/test_postgresql_integration.py \
  tests/test_harness_persistence_postgres.py -q
```

**Pass:** migration 到 0021、DB constraints、atomic job claim、Harness immutability 全绿。

## LOCAL-03 — Optional S3-compatible storage

安装 boto3，并配置一个 disposable S3/MinIO/SeaweedFS test endpoint。
运行 `tests/test_s3_storage.py`、object-store integration，并保留 bucket/object cleanup evidence。

**Pass:** S3 只是 storage adapter；SQLite/local-files 主流程不依赖它。

## LOCAL-04 — Optional Playwright smoke

```bash
uv sync --locked --group browser
uv run --group browser playwright install chromium
cd apps/ops-web && pnpm build && cd ../..
uv run --group browser python scripts/internal_app_release_gate.py \
  --web-dist-dir apps/ops-web/dist --browser
```

**Pass:** 真实 production bundle + FastAPI + Chromium 最小 smoke 通过。不要扩大成大量 browser tests。

## LOCAL-05 — Scientific audio provider clean-room install

在新的 venv 中安装并锁定项目决定支持的版本：

- numpy
- scipy
- soundfile
- librosa
- pyloudnorm
- soxr
- noisereduce

运行：

```bash
pytest tests/test_audio_capabilities.py -q
```

再使用真实 WAV/FLAC/mono/stereo/短音频/长音频 fixture 验证数值边界。

**Evidence:** provider version、license metadata、CPU/RAM、fixture hashes、结果 JSON。

## LOCAL-06 — Pedalboard license decision

不要仅因为 adapter 可运行就默认启用。

1. 法务/项目负责人确认 GPLv3 对项目分发方式的影响；
2. 若接受，显式安装并运行 `PedalboardProvider(license_accepted=True)` tests；
3. 若不接受，保持 `LICENSE_GATED`。

## LOCAL-07 — Demucs separation benchmark

要求：本地安装/固定 checkpoint，不自动下载；记录 code/model license 与 hash。

Corpus 至少包含：
- vocal-heavy;
- bass/drum overlap;
- mono/stereo;
- Burmese music examples;
- noisy/live recording。

Metrics: separation artifacts, runtime, VRAM/RAM, failure rate, downstream Mix Diagnosis impact。

**Gate:** 未通过 benchmark 前 `audio.separation.demucs` 保持 `REQUIRES_MODEL`，不得绑定生产 profile。

## LOCAL-08 — Singing F0 benchmark (TorchCREPE / Basic Pitch / pYIN)

比较：
- librosa pYIN baseline；
- TorchCREPE；
- Basic Pitch（适用时）。

必须包含 Burmese singing、vibrato、breathy voice、polyphonic bleed、octave-error cases。

Metrics: voiced/unvoiced、octave error、median cents error、latency。

**Gate:** 没有 evidence 不替换当前 `PENDING_BENCHMARK` profile。

## LOCAL-09 — Music structure provider benchmark

验证 all-in-one 或维护中的兼容替代实现。

Metrics: section-boundary tolerance、label consistency、runtime、model/license provenance。

## LOCAL-10 — Essentia decision

Essentia provider 保持 `LICENSE_GATED`，直到 AGPL/commercial license 与分发方式明确。
如批准，再实现/启用具体 capability；否则只保留 discovery metadata。

## LOCAL-11 — GPU/Torch matrix

至少记录 CPU + 目标 GPU 环境：

- torch / torchaudio versions；
- CUDA/ROCm/MPS availability；
- deterministic flags；
- model load time / peak VRAM；
- fallback behavior。

绝不把 GPU 缺失转成静默算法替换。

## LOCAL-12 — Expert calibration / hidden validation

用实现模型不可见的 corpus 验证 Source Inspection、Delivery QC、Mix Diagnosis、Mastering、Audio Repair。
重点指标：invalid action、unnecessary action、evidence completeness、human intervention、A/B preference。

这一步需要声音工程师/音乐人评价，自动测试不能替代。
