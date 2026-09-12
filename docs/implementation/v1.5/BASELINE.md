# v1.5 Baseline Freeze — P0-00

> 冻结时间：2026-09-11 · 执行任务：`tasks/P0/P0-00_Baseline_Freeze_Task_Guard.md`
> 任务状态的唯一来源仍是 `STATUS.md`；本页只记录可复现 baseline 事实，不承载任务状态。

## 1. Identity

| 项 | 值 |
|---|---|
| branch | `master` |
| frozen HEAD | `0a70f20fa7546f1e40e9c719fc3bdff1cc7a3e98` |
| HEAD message | `chore(refactor): finalize v1.4 compatibility cleanup` |
| uv | 0.12.9 |
| Python（uv 环境） | 3.14.7 |
| lockfile | `uv.lock` · sha256 `c312289251470bc4d21eb77ede11cb7b23eef05ad80900e210e5bbce8c2b6981` |
| workspace | 9 个 uv Python distribution + 1 个 pnpm 前端（`apps/ops-web`） |

- `uv lock --check`：PASS（64 packages resolved）。可复现锚点 = frozen HEAD + `uv.lock` 哈希。
- Working tree 相对 HEAD 有无关的未提交改动（文档整理、legacy 文件删除等），均被保留；
  baseline 复现以 frozen HEAD commit + lockfile 哈希为准，不依赖 working tree 状态。
- 历史 blocker（working tree 删除 `packages/adapters/src/adapters/runtime/`）**已解决**：
  `__init__.py` / `health.py` / `settings.py` 存在且与 HEAD 一致，
  `uv run pytest tests/internal_app/test_worker_settings.py -q` PASS（imports 正常）。
- 已知 pre-existing failure（不属于 P0-00 范围）：
  `tests/test_codex_harness.py::test_codex_distribution_has_no_claude_specific_root_manual`
  （根 `CLAUDE.md` 存在）。由 P0-01 处理。

## 2. Test entry points

| 层级 | 入口 |
|---|---|
| preflight | `make preflight`（`uv lock --check` + `uv sync --locked` + `apx status`/`apx specs`） |
| architecture gate | `make arch` = `uv run pytest tests/test_boundary.py tests/test_vocabulary.py -q` |
| doc/context harness | `uv run pytest tests/test_codex_harness.py -q` |
| focused | `uv run pytest <specific test file> -q`（如 `tests/internal_app/test_worker_settings.py`） |
| full suite | `make test` = `uv run pytest -q` |
| CI 等价 full check | `make check` = `scripts/codex-check.sh`（ruff check + format --check + pyright + OpenAPI snapshot + generated client diff + arch tests + full pytest） |
| infra smoke | `make infra-smoke` = `uv run python scripts/internal_app_infra_smoke.py` |
| frontend | `pnpm --dir apps/ops-web install --frozen-lockfile` / `test:run` / `build` |

## 3. v1.4 Domain baseline（冻结时的既有实现）

| Domain | 位置（冻结时点） |
|---|---|
| Asset / immutable Version / TransformOperation / Evidence 原语 | `packages/media-core/src/media_core/`（`assets.py` `versions.py` `operations.py` `evidence.py` `graph.py` `provenance.py` `timeline.py` `measurement.py` `canonical_data.py`） |
| audio-kernel contracts（canonical/timebase/loudness/estimator/separation） | `packages/audio-kernel/src/audio_kernel/` |
| Song / 结构 / mix / fingerprint / diagnosis / QC / performer / rights scaffolding | `verticals/burmese-music/src/burmese_music/` |
| LibraryService 兼容 facade + use cases | `verticals/burmese-music/src/burmese_music/application/library.py`、`application/analysis/run.py`、同目录 use case 模块（`create_song.py` `import_asset.py` `submit_qc.py` `request_generation.py` 等） |
| Internal Ops API（59 paths / 64 operations OpenAPI snapshot） | `apps/ops-api/src/audio_platform_ops_api/` 及 `routes/`（`songs.py` `assets.py` `versions.py` `jobs.py` `evidence.py` `eval_runs.py` `ratings.py` `benchmarks.py` `generation.py` `qc.py` `performer_tasks.py` `performance_orders.py` `upload_sessions.py`） |
| Worker（Redis/RQ durable job pattern） | `apps/worker/` |
| shared runtime settings/health | `packages/adapters/src/adapters/runtime/` |
| Eval / Benchmark 工具 | `tools/eval-harness/` |
| Ops Web（module-first console） | `apps/ops-web/` |
| 持久化 | PostgreSQL（durable truth）/ SQLite 开发回退；S3-compatible（SeaweedFS）；18 个 Alembic migration |

冻结时点**不存在**（全部是 v1.5 计划内工作，见 `STATUS.md`）：
`packages/audio-harness`、HarnessPackage/HarnessVersion/HarnessSnapshot、FormSpec runtime、
typed Rule AST evaluator、alias pinning、Cairn、dx-service、AI Runtime / `AIExecutionPort`。

## 4. Test evidence at freeze time（2026-09-11，uv 环境，Windows）

- focused：`uv run pytest tests/internal_app/test_worker_settings.py tests/test_codex_harness.py -q`
  → 10 passed, 1 failed（唯一失败即上述 CLAUDE.md invariant，PRE-EXISTING，P0-01 负责）。
- architecture gate：`uv run pytest tests/test_boundary.py tests/test_vocabulary.py -q` → 全部 PASS。
- full suite（补装 Playwright chromium、含 5 个新增 v1.5 task-guard tests）：
  `uv run pytest -q` → 379 passed, 10 skipped, 1 failed / ~55s。
  唯一 failed = CLAUDE.md invariant（PRE-EXISTING，P0-01 负责）。
  未装 Playwright browser 时 `tests/e2e/test_internal_app_release_gate.py` 会因环境缺依赖失败，
  `uv run playwright install chromium` 后 PASS——这是环境依赖，不是产品缺陷。

### Skips / 环境依赖

- 10 个 skip 全部位于 `tests/internal_app/test_postgresql_integration.py`：
  9 个需要 `AUDIO_PLATFORM_TEST_DATABASE_URL`，1 个需要 `AUDIO_PLATFORM_TEST_REDIS_URL`
  （未设置即跳过；缺失的 PostgreSQL/Redis 不能伪装成通过的 gate）。
- 该 PostgreSQL profile 在本机为 opt-in：曾尝试对本地共享 dev PostgreSQL（15432）运行，
  部分 PASS 后有测试挂起（>10 min），已中止并删除专用 test database；
  未跑完的部分按 NOT RUN 记录，triage 不属于 P0-00。
- `make infra-smoke` / e2e gate 依赖本地共享 Docker 服务（PostgreSQL/Redis/SeaweedFS）与 Playwright browser。

## 5. Guard

`tests/test_v15_task_guard.py`（P0-00 新增）机械守护：

- `STATUS.md` 存在，且每个 task 文件 ↔ STATUS 行一一对应，Depends 引用合法；
- 本文件存在且记录 frozen HEAD 与 lockfile 哈希；
- `packages/adapters/src/adapters/runtime/` 三个文件保持存在（blocker 不得回归）。

后续任务规则：一次一个 atomic task；不得弱化 invariant test 换绿；
不得绕过 `STATUS.md` 修改任务状态。
