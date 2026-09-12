# Source Code Audit — 2026-09-12

## Scope

审计输入：`audio-platform-codex-v1.4.1-source-audit-20260912-194128.7z`。

该包是 source/review package，不包含 `.git`、`node_modules`、运行时数据库和外部服务。
源码实际状态并非“纯 v1.4.1”：v1.4.1 closure 之上已经完成 v1.5 P0-00 ～ P0-15。
任务状态仍以 `STATUS.md` 为唯一来源。

## Confirmed findings

### F1 — Bearer scheme second-stage validation was case-sensitive

`FastAPI HTTPBearer` 接受大小写不同的 Bearer authentication scheme，并保留调用方 casing；
`audio_platform_ops_api.security._identity_from_request()` 随后又使用
`authorization.startswith("Bearer ")`，导致合法的 `bearer TOKEN` / `BEARER TOKEN` 被二次拒绝。

修复：scheme 使用 `casefold()` 比较，token 仍交给原 `TokenVerifier`；增加回归测试
`test_bearer_auth_scheme_is_case_insensitive`。

### F2 — Current documentation lagged behind implemented P0

以下 current-facing 文档仍把 `audio-harness` / Harness P0 写成 absent/planned：

- root `README.md`
- root `ARCHITECTURE.md`
- `docs/CURRENT_STATE.md`
- `docs/architecture/CURRENT-ARCHITECTURE.md`
- `docs/development/REPOSITORY-MAP.md`
- `docs/product/CAPABILITY-MATRIX.md`
- `docs/validation/CURRENT-BLOCKERS.md`
- `docs/validation/RELEASE-GATES.md`
- `AGENTS.md` / thin `CLAUDE.md`

已同步到当前边界：P0 DONE，P1 next；P1/P2/P3 仍不得写成 implemented。

### F3 — Old replacement-delivery manifests were active-looking root clutter

`REPLACEMENT_MANIFEST.md`、`replacement_*.json` 和一次性 delete scripts 描述的是
2026-09-11 文档替换流程，其 hash/status 已不是当前事实。

处理：最终整理阶段直接从当前工作树删除这些一次性交付文件；历史通过 Git history 追溯，避免旧 hash/status 继续伪装成当前 manifest。

### F4 — External audit packing script included `.codegraph`

本次上传包中 `.codegraph/codegraph.db` 约 18 MB；仓库自己的
`SOURCE-PACKAGE-POLICY.md` 和 `scripts/source_package.py` 已明确禁止 `.codegraph`。
该问题来自外部 audit packing script，而不是 repository packager。

外部脚本已修正：显式排除 `.codegraph`，优先使用 Git tracked + non-ignored untracked
文件列表，并改用普通文件方式写入 `PACKING_MANIFEST.txt`。

## Validation performed in the audit environment

### Passed

- `python -m compileall` over apps/packages/verticals/tools/scripts/tests：PASS。
- Harness + AI Runtime P0 focused tests：499 passed。
- Wider tests executable without Redis/RQ/Playwright integration dependencies：
  779 passed / 6 skipped；4 failures were all caused by absent `.git` metadata and invoked
  `git check-ignore`, `git ls-files`, `git diff`, or `git show`.
- After documentation updates: Codex/task/boundary/vocabulary guard subset：27 passed。
- After Bearer fix, `tests/internal_app/test_ops_api_mvp.py` under an import-only Redis stub：10 passed，
  including the new authentication regression test.

### Not re-run here

- Full locked `uv` environment: offline runner could not download the exact locked dependencies.
- Real Redis/RQ worker integration.
- Real PostgreSQL integration profile.
- Playwright browser release gate.
- Frontend pnpm test/build (node_modules intentionally absent from the source package).

These NOT-RUN items must not be represented as new PASS evidence. Existing P0 release evidence remains
recorded in `STATUS.md` (962 passed / 16 skipped / 0 failed at P0-15 closeout).

## Current conclusion

No additional confirmed product-code regression was found in the portions executable offline.
The only confirmed code defect found in this audit is F1; it is fixed with regression coverage.
The remainder of the changes are current-state/documentation and repository-delivery hygiene corrections.

Next implementation task remains P1-01 unless `STATUS.md` changes.


## 6. Documentation/root cleanup finalization

最终整理采用“Git history 负责历史、当前树只保留当前规范/仍被引用证据”的策略：

- 删除 root `CODEX_START.md`、旧 replacement manifest；
- 删除 `docs/archive/`、v1.1–v1.4 重复 refactor/task 副本、completed/result 副本；
- 删除已被本报告取代的 2026-09-11 source audit；
- 保留 `product-specs/internal-app`、`evidence/internal-app`、`exec-plans/active/0003-*`，因为测试/ADR/gate 仍引用它们；
- root `CLAUDE.md` 收敛为真正 thin entrypoint，移除与项目事实无关的本机工具说明。

由于 review archive 不含 `.git`，本次只能基于源码引用关系和仓库中记录的 revision evidence 判断；完整 Git history 由 `scripts/collect_external_validation_evidence.sh` 在用户本地工作树采集。
