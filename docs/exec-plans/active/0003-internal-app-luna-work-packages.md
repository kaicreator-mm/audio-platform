# Internal app upgrade: Luna work packages

Status: active

Owner: Sol for decisions; Luna for leaf implementation; humans for evidence gates

Created: 2026-08-27

## Goal

Convert `docs/CODEX-INTERNAL-APP-UPGRADE.md` into a dispatchable set of small Luna tasks. A task may be sent to Luna only when its exact decision contracts are accepted, its predecessor IDs are complete, and its named files and command still match the repository.

This plan decomposes the upgrade. It does not approve the upgrade architecture or change the current milestone by itself.

## Why now

The target document describes PostgreSQL 18, Redis 8 with RQ, SeaweedFS S3, FastAPI, React, and a Burmese-music application layer. The repository currently has a dependency-free WSGI API, DB-API PostgreSQL adapters, a transactional outbox, an optional Temporal bridge, provider-neutral filesystem/S3 stores, and Phase 0/1 scope documents. Giving the whole target document to Luna would make it choose migration, schema, retry, security, and storage semantics implicitly.

Important live conflicts:

| Area | Current code | Target document | Consequence |
| --- | --- | --- | --- |
| Milestone | Phase 0 validation + Phase 1 scaffolding | Internal production app through Phase 2.5 | HCD-01 must re-authorize scope |
| API/access | WSGI `apps/api`; HMAC tenant/quota contract | FastAPI ops API; operator token; no multi-tenant SaaS | HCD-02/HCD-05 must define migration and retained behavior |
| Persistence | PostgreSQL 16 compose; DB-API repositories; `001_phase2_foundation.sql` | PostgreSQL 18; SQLAlchemy 2; Alembic | HCD-03 must define one upgrade path and one source of truth |
| Execution | Outbox plus Temporal composition bridge | Redis/RQ; explicitly no Temporal | HCD-04 must define retirement, recovery, and paid-call safety |
| Storage | put/get/hard-delete/sweep/audit; S3 `_head` is private | metadata/exists/copy/range/presign and possibly multipart | HCD-06 plus a real SeaweedFS spike must decide support |
| Numbering | ADRs 0016–0024 and plan 0002 are occupied | Source document proposes ADRs 0016–0020 and plans from 0002 | Never reuse those numbers |

## Scope

- Decision evidence tasks that are safe before architecture approval.
- Upgrade 0–8 leaf tasks for infrastructure, persistence, object storage, jobs, application services, ops API, ops web, integration, security, and operations.
- Explicit coverage for `operation_inputs`, `analysis_artifacts`, `version_artifacts`, and the generation, analysis, diagnosis, evidence, benchmarks, and system surfaces.
- Conditional Phase 2 and Phase 2.5 tasks behind human evidence gates.
- Docker verification only against the already-running external Compose project `v2` defined by `D:/Data/Docker/citylink/v2/docker-compose.yml`; no repository Compose writes or lifecycle commands.

## Non-goals

- Letting Luna author an ADR or choose architecture, packages, versions, schema, HTTP contracts, security policy, retry policy, retention policy, UX behavior, or provider capabilities.
- Temporal, MinIO, a second object store, production SQLite, public APIs, creator-web, payments, full SaaS authentication, multi-tenancy, or Kubernetes.
- Fabricated Burmese ratings, benchmarks, thresholds, costs, provider claims, rights, consent, or auditory QC.
- Deleting or rewriting `apps/api`, existing DB-API adapters, the outbox, or the Temporal bridge inside a leaf task. Their migration/retirement requires an explicit Sol task after its ADR is accepted.
- Mutating unrelated host containers, networks, volumes, databases, buckets, or credentials.

## Sol internal MVP integration

Status: complete (2026-08-27)

The accepted internal-only profile is implemented as a runnable vertical
service, FastAPI operations API, optional Redis/RQ worker, and React/Vite
console. Its bounded scope is factual local-media ingestion, content hashing,
immutable version lineage, metadata analysis, waveform inspection, jobs,
operator/audit views, and dependency health. SQLite/local-filesystem defaults
make the profile usable offline; external PostgreSQL/Redis/SeaweedFS values are
provided only through `AUDIO_PLATFORM_*` environment variables and the
already-running Compose project documented in HCD-08.

This Sol integration does not mark HUMAN-SW-01, HUMAN-01, HUMAN-VOICE-01, or
HUMAN-PILOT-01 accepted. Evaluation ratings, provider/model promotion,
synthetic voice, performer/rights decisions, and pilot execution remain
fail-closed and are still dispatched only after their real evidence gates.

The implementation path is intentionally additive: the legacy `apps/api`
quota shell and existing Phase 2 foundation adapters remain available, while
Alembic revisions `0001_phase2_foundation_baseline` through
`0014_upload_storage_fields` provide the linear bridge and internal tables
without editing `infra/compose.yaml`.

## Source-of-truth files

- `AGENTS.md`
- `README.md`
- `ARCHITECTURE.md`
- `docs/CODEX-INTERNAL-APP-UPGRADE.md`
- `docs/product-specs/phase-boundaries.md`
- `docs/PLANS.md`
- `docs/exec-plans/active/0002-phase2-3-technical-debt.md`
- `docs/exec-plans/active/0003-internal-app-gates.toml`
- `docs/product-specs/internal-app/CONTRACT-SCHEMA.md`
- `adr/README.md`
- `pyproject.toml`
- External runtime configuration (read-only): `D:/Data/Docker/citylink/v2/docker-compose.yml` and `D:/Data/Docker/citylink/v2/.env`
- `infra/postgres/001_phase2_foundation.sql`
- `apps/api/src/audio_platform_api/app.py`
- `packages/adapters/src/adapters/storage/{base,filesystem,s3,postgres}.py`
- `packages/adapters/src/adapters/{workflows,quota}.py`

CodeGraph was used before file search to verify current symbols and callers.

## Acceptance criteria

- Every Luna row has one ID, one concrete deliverable, exact source/test writes, concrete predecessor IDs, and an executable targeted command.
- Every high-cost choice is resolved in an accepted contract before its dependent row can start.
- Every task writes a separate result record, so parallel tasks never edit this plan for progress.
- Current WSGI, DB-API, outbox/Temporal, S3, quota, and Phase 0/1 behavior is migrated or retained explicitly rather than silently overwritten.
- The table/API coverage matrix maps every required target area to named task IDs.
- Human and live-environment claims remain gates, not Luna-generated values.
- A fresh Luna reader can select a row and know when to start, where to write, what to run, and when to stop.

## Gate registry and decision contracts

The machine-readable registry is `docs/exec-plans/active/0003-internal-app-gates.toml`; its format is defined by `docs/product-specs/internal-app/CONTRACT-SCHEMA.md`. All gates use exactly `pending`, `accepted`, or `blocked`; there is no separate `passed` spelling. A gate is usable only when:

1. registry `status = "accepted"`;
2. registry `contract_complete = true`;
3. the exact evidence/contract file exists;
4. registry fields `accepted_by`, `accepted_at`, `decision_ref`, `artifact_schema`, and `evidence_sha256` satisfy the schema and hash the exact evidence bytes;
5. every registry `required_inputs` path exists; when a path is an exact write of a task or is itself a task-result path, that task result is `complete` with targeted/full-check exit 0; non-task inputs require existence only;
6. the evidence contains no banned `TBD`, `TODO`, `<placeholder>`, or empty required section;
7. after LUN-PRE-05, `uv run python scripts/check_internal_app_gates.py --registry docs/exec-plans/active/0003-internal-app-gates.toml --require HCD-01 --require HCD-02` exits 0 for the exact gates requested by a row.

The checker CLI accepts one or more repeated `--require <ID>` flags. Exit codes are fixed: `0` all requested gates accepted and valid; `2` invalid CLI/registry/schema; `3` pending gate; `4` blocked gate; `5` missing, stale-hash, incomplete, or placeholder-bearing evidence. It prints only gate IDs and failure classes, never evidence contents or secrets.

At this snapshot the next free ADR is 0033, but no number is reserved. Re-check `adr/README.md` immediately before authoring an ADR. The upgrade document's proposed ADR 0016–0020 numbers must not be reused.

| Gate | Owner | Exact contract/evidence path | Contract must freeze |
| --- | --- | --- | --- |
| HCD-01 | Sol + human | `docs/product-specs/internal-app/scope-contract.md` | Authorized phases, retained evidence gates, non-goals, compatibility period |
| HCD-02 | Sol | `docs/product-specs/internal-app/runtime-contract.md` | Exact app/import paths below, dependency versions, image tags/digests, env names, startup ownership, fate of `apps/api` |
| HCD-03 | Sol | `docs/product-specs/internal-app/data-contract.md` | Exact tables/columns/types/keys/FKs/indexes/delete rules; repository method signatures/errors/order/idempotency; UoW/nested/rollback/audit boundaries; 001→Alembic migration |
| HCD-04 | Sol + repository owner | `docs/product-specs/internal-app/job-contract.md` | Exact job kinds, queues, states/transitions, DB-first enqueue, outbox/Temporal fate, retry/cancel/recovery, paid-call disposition |
| HCD-05 | Sol + repository owner | `docs/product-specs/internal-app/access-contract.md` | Operator identity/roles, token storage/rotation, endpoint authorization, CORS/CSRF, audit owner/events, download/upload authorization, secret redaction |
| HCD-06 | Sol + repository owner | `docs/product-specs/internal-app/object-storage-contract.md` | Method signatures/errors, metadata, overwrite/version rules, range/presign/multipart, key/bucket policy, orphan definition/grace/in-flight handling, delete approval ID/audit owner |
| HCD-07 | Sol | `docs/product-specs/internal-app/api-web-contract.md` | Exact routes/verbs/DTO/errors, OpenAPI/client commands, session behavior, router/toolchain, page states/fixtures, DAG/waveform/upload contracts |
| HCD-08 | Sol + repository owner | `docs/product-specs/internal-app/operations-contract.md` | Already-running external Compose project `v2` at `D:/Data/Docker/citylink/v2/docker-compose.yml`; read-only health/config inspection and credential-source commands; resource allowlist; no repository or external Compose lifecycle; any synthetic seed must target an explicitly isolated fixture without changing service definitions; E2E fixture lifecycle; backup/restore objectives; pilot manifest/authorization/report/evidence schemas and output URIs; logs/metrics; rollout/rollback |
| HUMAN-SW-01 | Infrastructure operator | `docs/evidence/internal-app/seaweedfs-capabilities.json` | Actual endpoint/version/config/time and raw metadata/copy/range/presign/multipart/abort observations |
| HUMAN-01 | Native speakers + accountable owner | `docs/evidence/internal-app/phase1-gate.md` | Real coverage/ratings/calibration and exact provider/model/use-case evidence |
| HUMAN-VOICE-01 | Rights/provider/accountable owners | `docs/evidence/internal-app/synthetic-voice-gate.md` | Passed synthetic-voice evidence, provider/model/use-case binding, paid-call policy, rights/consent |
| HUMAN-PILOT-01 | Rights/corpus/operations owners | `docs/evidence/internal-app/pilot-authorization.md` | Exact approved manifest hash, 20–100-song corpus authority, allowed operator/run window, output destinations, revocation contact |

Concrete dispatch paths are fixed to:

- `apps/ops-api/src/audio_platform_ops_api`
- `apps/worker/src/audio_platform_worker`
- `apps/ops-web`
- `packages/adapters/src/adapters/runtime`
- `verticals/burmese-music/src/burmese_music/application`
- `verticals/burmese-music/src/burmese_music/persistence`
- `infra/postgres/alembic`
- Python tests under `tests/internal_app`

HCD-02/HCD-03/HCD-07 must explicitly accept these paths and the commands in the rows. If a decision selects another path or tool, Sol must revise affected rows and repeat the Luna reader test before marking that gate accepted. Luna never substitutes a path or command.

The source upgrade document sketches `src/ops_api`, `src/audio_worker`, and one `application/ports.py`; this plan proposes repository-style import names and split port modules. Those proposals are not approved by this plan. HCD-02/HCD-03 must either accept them verbatim or revise every affected row before their gates can become accepted.

Dependency cells use one deterministic compression rule: `DB-04` means `LUN-DB-04`, and `DB-04/05/12` expands to `LUN-DB-04`, `LUN-DB-05`, and `LUN-DB-12`. The same rule applies to PRE/DOC/INF/OBJ/JOB/APP/API/WEB/OPS/PH2/PILOT. `HCD-01/02` expands to `HCD-01` and `HCD-02`; HUMAN gate IDs are always written in full. A slash is a list, never a numeric range. Result filenames always use the full `LUN-...` ID.

## Luna task protocol

### Dispatch rule

Dispatch exactly one row. Do not dispatch a wave, a range, or text such as “repeat for each endpoint.” The prompt is:

```text
Execute only <TASK-ID> from docs/exec-plans/active/0003-internal-app-luna-work-packages.md.
Read root and nearest AGENTS.md files and every named gate contract. Use CodeGraph before grep/find/read.
Run make preflight before editing, or the exact Windows equivalent in Validation when make is unavailable. Verify gates and predecessor result files.
Run the canonical write-state checker for <TASK-ID> and require exit 0 before editing.
Write only the row's exact files plus docs/exec-plans/results/0003/<TASK-ID>.md.
Add or update the named test first. Do not make architecture/product/schema/security/retry/retention/provider decisions.
Run the row's targeted command and then make check. Do not stage, commit, reset, clean, or fix unrelated failures.
If any prerequisite, file path, contract value, or expected behavior is missing or contradictory, stop without implementation and write a blocked result.
```

### Result isolation

Every task owns exactly `docs/exec-plans/results/0003/<TASK-ID>.md` in addition to its table write set. Use the template in `docs/exec-plans/results/0003/README.md`. No Luna task edits this plan or the gate registry. A predecessor is complete only when its result file says `Status: complete`, records before/after SHA-256 for every changed exact-write file—including generated, lock, configuration, and test files—and contains exit code 0 for the targeted command and for every full-check command.

Every non-PRE task has the implicit predecessor LUN-PRE-06, even where the compact table omits it. Its canonical overlap command is:

```text
uv run python scripts/check_internal_app_write_state.py --plan docs/exec-plans/active/0003-internal-app-luna-work-packages.md --baseline docs/evidence/internal-app/baseline.json --results-dir docs/exec-plans/results/0003 --task <TASK-ID>
```

Exit `0` means every exact-write path matches the baseline or latest ordered predecessor record; `2` means invalid arguments/plan/baseline/result schema; `6` means an unrecognized overlap. It prints paths and failure classes but not file contents. PRE-01 through PRE-06 use their direct predecessor/hash checks because they bootstrap this command.

### Dirty worktree and failure rules

- This repository may legitimately begin with staged/untracked scaffold files. LUN-PRE-01 records `absent` or the exact SHA-256 plus porcelain status for every existing exact-write target in this registry; that snapshot is the initial recognized state, not a requirement for a clean worktree.
- Before editing, compare every exact write path with its LUN-PRE-01 snapshot and the latest complete predecessor result that wrote the same path. The current bytes/status must match the newest recorded state. On any mismatch, write `Status: blocked` and `Blocker kind: overlap`; do not overwrite or absorb it.
- Preserve unrelated changes and do not stage them.
- Compare failures with LUN-PRE-01. A targeted-test failure is always owned by the task. A full-check failure already proven in the baseline is recorded as `Status: blocked` and `Blocker kind: existing`; do not opportunistically fix it.
- A task that needs any file not named in its row is blocked. Sol may split/revise the row; Luna may not expand it.
- A task that exceeds eight non-generated files or roughly 500 net handwritten lines stops before a partial architecture change.
- Ephemeral dependency/build outputs such as `.venv`, `node_modules`, Python caches, and tool caches are not source writes; they may be created only by the row's exact validation command and must remain untracked.
- The dispatcher must not run two tasks concurrently when their exact write sets intersect. Shared-file tasks below also carry explicit predecessor chains; if an intersection lacks an ordering edge, dispatch stops and this plan is repaired first.

### Universal stop conditions

Stop without guessing if a required gate is not accepted, a predecessor is incomplete, a contract lacks an exact signature/state/error/path/fixture, a test invariant would be weakened, or execution would touch real credentials, paid providers, destructive production data, unrelated Docker resources, subjective audio judgment, ratings, thresholds, costs, rights, or consent.

## Work breakdown

- [x] PRE: capture baseline evidence and add the gate validator.
- [x] HCD: HCD-01 through HCD-08 are accepted; all four HUMAN gates remain independent, fail-closed stop points awaiting real evidence.
- [x] DOC: apply accepted repository boundaries and scoped instructions.
- [x] INF: establish approved local infrastructure, configuration, and health probes.
- [x] DB: introduce the approved Alembic/SQLAlchemy path and repositories.
- [x] OBJ: prove and implement the approved SeaweedFS S3 contract; live provider
  capability evidence remains HUMAN-SW-01.
- [x] JOB: implement PostgreSQL-authoritative RQ execution and recovery.
- [x] APP: implement transport-neutral Burmese-music application services.
- [x] API: expose fixed internal FastAPI contracts.
- [x] WEB: implement fixed React operation-console slices.
- [x] OPS: verify bounded recovery, security, observability, runbooks, and the
  external Compose allowlist without taking ownership of its lifecycle.
- [ ] PH2/PILOT: proceed only after human gates.

In every table, the exact result file described above is implicitly part of `Writes`. All implementation rows begin in `pending`; only PRE rows are dispatchable before HCD acceptance.

### PRE — safe decision evidence

| ID | Deliverable | Requires | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-PRE-01 | Record machine-readable preflight/check commands, exit codes, tool versions, worktree summary, exact pre-existing failures, and SHA-256/status or `absent` for every task exact-write target; no capability conclusions | none | `docs/evidence/internal-app/baseline.json`; `tests/internal_app/test_baseline_evidence.py` | `uv run pytest tests/internal_app/test_baseline_evidence.py -q` |
| LUN-PRE-02 | Inventory every current WSGI route, auth input, tenant/quota behavior, caller, and characterization test in the exact evidence schema; no target recommendation | none | `docs/evidence/internal-app/current-api.json`; `tests/internal_app/test_current_api_evidence.py` | `uv run pytest tests/internal_app/test_current_api_evidence.py -q` |
| LUN-PRE-03 | Inventory every table in `001_phase2_foundation.sql`, DB-API repository, transaction behavior, and coverage gap in the exact evidence schema; no proposed schema | none | `docs/evidence/internal-app/current-persistence.json`; `tests/internal_app/test_current_persistence_evidence.py` | `uv run pytest tests/internal_app/test_current_persistence_evidence.py -q` |
| LUN-PRE-04 | Inventory S3 methods/policies plus outbox/workflow/Temporal behavior/tests in the exact evidence schema; unknowns remain unknown | none | `docs/evidence/internal-app/current-execution-storage.json`; `tests/internal_app/test_current_execution_storage_evidence.py` | `uv run pytest tests/internal_app/test_current_execution_storage_evidence.py -q` |
| LUN-PRE-05 | Implement the fixed registry/contract validator CLI and exit-code behavior above | PRE-01/02/03/04 | `scripts/check_internal_app_gates.py`; `tests/internal_app/test_internal_app_gates.py` | `uv run pytest tests/internal_app/test_internal_app_gates.py -q` |
| LUN-PRE-06 | Implement the canonical write-state checker, compressed dependency-ID expansion, newest-writer selection, hash/status comparison, and exit codes above | PRE-01/05 | `scripts/check_internal_app_write_state.py`; `tests/internal_app/test_internal_app_write_state.py` | `uv run pytest tests/internal_app/test_internal_app_write_state.py -q` |

### DOC — accepted scope and package instructions

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-DOC-01 | Apply the accepted milestone/package-boundary map while preserving CodeGraph/RTK instructions and executable invariants | HCD-01/02/03/04/05/06/07; PRE-05 | `AGENTS.md`; `ARCHITECTURE.md`; `docs/product-specs/phase-boundaries.md`; `tests/test_boundary.py` | `uv run pytest tests/test_boundary.py -q` |
| LUN-DOC-02 | Add exact scoped instructions for ops-api only | HCD-02/05/07; DOC-01 | `apps/ops-api/AGENTS.md`; `tests/internal_app/test_ops_api_agents.py` | `uv run pytest tests/internal_app/test_ops_api_agents.py -q` |
| LUN-DOC-03 | Add exact scoped instructions for the RQ worker only | HCD-02/04; DOC-01 | `apps/worker/AGENTS.md`; `tests/internal_app/test_worker_agents.py` | `uv run pytest tests/internal_app/test_worker_agents.py -q` |
| LUN-DOC-04 | Add exact scoped instructions for ops-web only | HCD-02/05/07; DOC-01 | `apps/ops-web/AGENTS.md`; `tests/internal_app/test_ops_web_agents.py` | `uv run pytest tests/internal_app/test_ops_web_agents.py -q` |
| LUN-DOC-05 | Add exact scoped instructions for the Burmese application layer only | HCD-02/03/04; DOC-01 | `verticals/burmese-music/src/burmese_music/application/AGENTS.md`; `tests/internal_app/test_application_agents.py` | `uv run pytest tests/internal_app/test_application_agents.py -q` |
| LUN-DOC-06 | Add exact scoped instructions for Burmese persistence only | HCD-03; DOC-01 | `verticals/burmese-music/src/burmese_music/persistence/AGENTS.md`; `tests/internal_app/test_persistence_agents.py` | `uv run pytest tests/internal_app/test_persistence_agents.py -q` |

### INF — infrastructure/configuration

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-INF-01 | Verify the already-running external PostgreSQL 18 image/config and health contract; do not edit repository Compose or validate SQL in this task | HCD-01/02/03/08; PRE-05; DOC-01 | `tests/internal_app/test_compose_postgres.py` | `uv run pytest tests/internal_app/test_compose_postgres.py -q` |
| LUN-INF-02 | Verify the already-running external Redis 8 service and health contract; do not edit repository Compose | HCD-01/02/04/08; PRE-05; INF-01 | `tests/internal_app/test_compose_redis.py` | `uv run pytest tests/internal_app/test_compose_redis.py -q` |
| LUN-INF-03 | Verify the already-running external SeaweedFS topology and health contract; make no compatibility claim or repository Compose change | HCD-01/02/06/08; PRE-05; INF-02 | `tests/internal_app/test_compose_seaweedfs.py` | `uv run pytest tests/internal_app/test_compose_seaweedfs.py -q` |
| LUN-INF-04 | Implement the exact settings fields/validation/redaction in runtime contract; import performs no I/O | HCD-02/03/04/05/06; PRE-05 | `packages/adapters/src/adapters/runtime/__init__.py`; `packages/adapters/src/adapters/runtime/settings.py`; `tests/internal_app/test_runtime_settings.py` | `uv run pytest tests/internal_app/test_runtime_settings.py -q` |
| LUN-INF-05 | Add the exact typed PostgreSQL health probe; no mutation | HCD-02/03; INF-04 | `packages/adapters/src/adapters/runtime/health.py`; `tests/internal_app/test_postgres_health.py` | `uv run pytest tests/internal_app/test_postgres_health.py -q` |
| LUN-INF-06 | Add the exact typed Redis health probe; no key mutation | HCD-02/04; INF-04/05 | `packages/adapters/src/adapters/runtime/health.py`; `tests/internal_app/test_redis_health.py` | `uv run pytest tests/internal_app/test_redis_health.py -q` |
| LUN-INF-07 | Add the exact typed S3 health probe; no bucket creation | HCD-02/06; INF-04/06 | `packages/adapters/src/adapters/runtime/health.py`; `tests/internal_app/test_s3_health.py` | `uv run pytest tests/internal_app/test_s3_health.py -q` |
| LUN-INF-08 | Add one read-only smoke runner limited to external Compose project `v2` and the HCD-08 resource allowlist; never start, stop, recreate, or remove external services | HCD-08; INF-01/02/03/05/06/07/11 | `scripts/internal_app_infra_smoke.py`; `tests/internal_app/test_infra_smoke_guardrails.py` | `uv run pytest tests/internal_app/test_infra_smoke_guardrails.py -q` |
| LUN-INF-09 | Add only the approved Make target that invokes the already-tested smoke runner | HCD-08; INF-08 | `Makefile`; `tests/internal_app/test_infra_smoke_make_target.py` | `uv run pytest tests/internal_app/test_infra_smoke_make_target.py -q` |
| LUN-INF-10 | Prove existing `001_phase2_foundation.sql` loads on the already-running external PostgreSQL 18 service; edit no schema or Compose configuration | HCD-03/08; INF-01/08 | `tests/internal_app/integration/test_postgres18_foundation_migration.py` | `uv run pytest tests/internal_app/integration/test_postgres18_foundation_migration.py -q` |
| LUN-INF-11 | Verify the external Compose definition, live service labels, project safety, and HCD-08 allowlist without modifying or managing the external project | HCD-02/03/04/06/08; INF-03 | `tests/internal_app/test_compose_contract_conformance.py` | `uv run pytest tests/internal_app/test_compose_contract_conformance.py -q` |
| LUN-INF-12 | Add the exact typed RQ worker-presence health probe over Redis registry state; no worker or Redis mutation | HCD-02/04; INF-06; JOB-02 | `packages/adapters/src/adapters/runtime/health.py`; `tests/internal_app/test_worker_health.py` | `uv run pytest tests/internal_app/test_worker_health.py -q` |

### DB — SQLAlchemy/Alembic and repositories

DB-04 through DB-11 are convergence slices, not unconditional `CREATE TABLE` instructions. HCD-03 must map every existing `001_phase2_foundation.sql` table/name to create, alter, retain, rename, or retire behavior; Luna follows that mapping exactly and never creates a duplicate source of truth.

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-DB-01 | Add only accepted SQLAlchemy/Alembic dependencies and deterministic lock entries | HCD-02/03; PRE-05; DOC-01/05/06 | `pyproject.toml`; `verticals/burmese-music/pyproject.toml`; `uv.lock`; `tests/internal_app/test_persistence_dependencies.py` | `uv run pytest tests/internal_app/test_persistence_dependencies.py -q` |
| LUN-DB-02 | Create importable Alembic/persistence scaffolds with no DB connection on import | HCD-03; DB-01 | `alembic.ini`; `infra/postgres/alembic/env.py`; `infra/postgres/alembic/script.py.mako`; `verticals/burmese-music/src/burmese_music/persistence/__init__.py`; `verticals/burmese-music/src/burmese_music/persistence/models/__init__.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/__init__.py`; `tests/internal_app/test_alembic_scaffold.py` | `uv run pytest tests/internal_app/test_alembic_scaffold.py -q` |
| LUN-DB-03 | Encode only the accepted `001_phase2_foundation.sql`→Alembic baseline bridge | HCD-03; INF-10; DB-02 | `infra/postgres/alembic/versions/0001_phase2_foundation_baseline.py`; `tests/internal_app/test_alembic_baseline_bridge.py` | `uv run pytest tests/internal_app/test_alembic_baseline_bridge.py -q` |
| LUN-DB-04 | Add only `operators` schema/model from the accepted data contract | HCD-03; DB-03 | `infra/postgres/alembic/versions/0002_operators.py`; `verticals/burmese-music/src/burmese_music/persistence/models/operators.py`; `tests/internal_app/test_schema_operators.py` | `uv run pytest tests/internal_app/test_schema_operators.py -q` |
| LUN-DB-05 | Add only `songs` schema/model | HCD-03; DB-04 | `infra/postgres/alembic/versions/0003_songs.py`; `verticals/burmese-music/src/burmese_music/persistence/models/songs.py`; `tests/internal_app/test_schema_songs.py` | `uv run pytest tests/internal_app/test_schema_songs.py -q` |
| LUN-DB-06 | Add `assets` and `version_assets`, and map the accepted model to existing baseline `track_versions`; never create a shadow version table | HCD-03; DB-05 | `infra/postgres/alembic/versions/0004_asset_version_graph.py`; `verticals/burmese-music/src/burmese_music/persistence/models/assets.py`; `verticals/burmese-music/src/burmese_music/persistence/models/versions.py`; `tests/internal_app/test_schema_asset_version_graph.py` | `uv run pytest tests/internal_app/test_schema_asset_version_graph.py -q` |
| LUN-DB-07 | Converge only canonical `transform_operations`, `operation_inputs`, and `activities` as the accepted operation aggregate; HCD-03 must map any legacy/target alias explicitly | HCD-03; DB-06 | `infra/postgres/alembic/versions/0005_transform_operations.py`; `verticals/burmese-music/src/burmese_music/persistence/models/transform_operations.py`; `tests/internal_app/test_schema_transform_operations.py` | `uv run pytest tests/internal_app/test_schema_transform_operations.py -q` |
| LUN-DB-08 | Map `AnalysisArtifact` to existing baseline `artifact_blobs` and retain existing `version_artifacts`; add only accepted constraints/indexes, never shadow tables | HCD-03; DB-07 | `infra/postgres/alembic/versions/0006_artifact_links.py`; `verticals/burmese-music/src/burmese_music/persistence/models/artifacts.py`; `tests/internal_app/test_schema_artifact_links.py` | `uv run pytest tests/internal_app/test_schema_artifact_links.py -q` |
| LUN-DB-09 | Add only `jobs` and append-only `audit_events` | HCD-03/04/05; DB-08 | `infra/postgres/alembic/versions/0007_jobs_audit.py`; `verticals/burmese-music/src/burmese_music/persistence/models/jobs.py`; `verticals/burmese-music/src/burmese_music/persistence/models/audit.py`; `tests/internal_app/test_schema_jobs_audit.py` | `uv run pytest tests/internal_app/test_schema_jobs_audit.py -q` |
| LUN-DB-10 | Add only accepted eval run/objective/evidence tables and bindings | HCD-03; DB-09 | `infra/postgres/alembic/versions/0008_eval_runs_evidence.py`; `verticals/burmese-music/src/burmese_music/persistence/models/evals.py`; `tests/internal_app/test_schema_eval_runs_evidence.py` | `uv run pytest tests/internal_app/test_schema_eval_runs_evidence.py -q` |
| LUN-DB-11 | Add only accepted rating/rater uniqueness tables and constraints | HCD-03/05; DB-10 | `infra/postgres/alembic/versions/0009_eval_ratings.py`; `verticals/burmese-music/src/burmese_music/persistence/models/ratings.py`; `tests/internal_app/test_schema_eval_ratings.py` | `uv run pytest tests/internal_app/test_schema_eval_ratings.py -q` |
| LUN-DB-12 | Implement only the accepted operator repository port/adapter | HCD-03; APP-01; DB-04 | `verticals/burmese-music/src/burmese_music/application/ports/operators.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/operators.py`; `tests/internal_app/test_operator_repository.py` | `uv run pytest tests/internal_app/test_operator_repository.py -q` |
| LUN-DB-13 | Implement only the accepted song repository port/adapter | HCD-03; APP-01; DB-05 | `verticals/burmese-music/src/burmese_music/application/ports/songs.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/songs.py`; `tests/internal_app/test_song_repository.py` | `uv run pytest tests/internal_app/test_song_repository.py -q` |
| LUN-DB-14 | Implement only the accepted asset/version-graph repository port/adapter | HCD-03; APP-01; DB-06 | `verticals/burmese-music/src/burmese_music/application/ports/assets.py`; `verticals/burmese-music/src/burmese_music/application/ports/versions.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/assets.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/versions.py`; `tests/internal_app/test_asset_version_repositories.py` | `uv run pytest tests/internal_app/test_asset_version_repositories.py -q` |
| LUN-DB-15 | Implement only the accepted transform-operation/input/activity repository port/adapter | HCD-03; APP-01; DB-07 | `verticals/burmese-music/src/burmese_music/application/ports/transform_operations.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/transform_operations.py`; `tests/internal_app/test_transform_operation_repository.py` | `uv run pytest tests/internal_app/test_transform_operation_repository.py -q` |
| LUN-DB-16 | Implement only the accepted analysis/version-artifact repository port/adapter | HCD-03; APP-01; DB-08 | `verticals/burmese-music/src/burmese_music/application/ports/artifacts.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/artifacts.py`; `tests/internal_app/test_artifact_repository.py` | `uv run pytest tests/internal_app/test_artifact_repository.py -q` |
| LUN-DB-17 | Implement only the accepted job repository port/adapter | HCD-03/04; APP-01; DB-09 | `verticals/burmese-music/src/burmese_music/application/ports/jobs.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/jobs.py`; `tests/internal_app/test_job_repository.py` | `uv run pytest tests/internal_app/test_job_repository.py -q` |
| LUN-DB-18 | Implement only the accepted append-only audit repository port/adapter | HCD-03/05; APP-01; DB-09 | `verticals/burmese-music/src/burmese_music/application/ports/audit.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/audit.py`; `tests/internal_app/test_audit_repository.py` | `uv run pytest tests/internal_app/test_audit_repository.py -q` |
| LUN-DB-19 | Implement only the accepted eval/rating repository port/adapter | HCD-03/05; APP-01; DB-10/11 | `verticals/burmese-music/src/burmese_music/application/ports/evals.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/evals.py`; `tests/internal_app/test_eval_repository.py` | `uv run pytest tests/internal_app/test_eval_repository.py -q` |
| LUN-DB-20 | Implement only the accepted unit-of-work transaction boundary | HCD-03; DB-12/13/14/15/16/17/18/19 | `verticals/burmese-music/src/burmese_music/application/ports/unit_of_work.py`; `verticals/burmese-music/src/burmese_music/persistence/unit_of_work.py`; `tests/internal_app/test_unit_of_work.py` | `uv run pytest tests/internal_app/test_unit_of_work.py -q` |
| LUN-DB-21 | Add only the accepted `0010_upload_sessions` schema/model/repository aggregate | HCD-03/05/06; DB-11/20 | `infra/postgres/alembic/versions/0010_upload_sessions.py`; `verticals/burmese-music/src/burmese_music/application/ports/upload_sessions.py`; `verticals/burmese-music/src/burmese_music/persistence/models/upload_sessions.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/upload_sessions.py`; `tests/internal_app/test_upload_session_repository.py` | `uv run pytest tests/internal_app/test_upload_session_repository.py -q` |

### OBJ — object contract and SeaweedFS spike

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-OBJ-01 | Add only the accepted public metadata/head protocol | HCD-06; PRE-05; DOC-01 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_object_head_contract.py` | `uv run pytest tests/internal_app/test_object_head_contract.py -q` |
| LUN-OBJ-02 | Implement metadata/head only for filesystem storage | HCD-06; OBJ-01 | `packages/adapters/src/adapters/storage/filesystem.py`; `tests/internal_app/test_filesystem_head.py` | `uv run pytest tests/internal_app/test_filesystem_head.py -q` |
| LUN-OBJ-03 | Implement metadata/head only for S3 storage, promoting existing private behavior without semantic drift | HCD-06; OBJ-01 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_head.py` | `uv run pytest tests/internal_app/test_s3_head.py -q` |
| LUN-OBJ-04 | Add only the accepted exists protocol | HCD-06; OBJ-01 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_object_exists_contract.py` | `uv run pytest tests/internal_app/test_object_exists_contract.py -q` |
| LUN-OBJ-05 | Implement exists only for filesystem storage | HCD-06; OBJ-02/04 | `packages/adapters/src/adapters/storage/filesystem.py`; `tests/internal_app/test_filesystem_exists.py` | `uv run pytest tests/internal_app/test_filesystem_exists.py -q` |
| LUN-OBJ-06 | Implement exists only for S3 storage | HCD-06; OBJ-03/04 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_exists.py` | `uv run pytest tests/internal_app/test_s3_exists.py -q` |
| LUN-OBJ-07 | Add only the accepted copy protocol | HCD-06; OBJ-04 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_object_copy_contract.py` | `uv run pytest tests/internal_app/test_object_copy_contract.py -q` |
| LUN-OBJ-08 | Implement copy only for filesystem storage | HCD-06; OBJ-05/07 | `packages/adapters/src/adapters/storage/filesystem.py`; `tests/internal_app/test_filesystem_copy.py` | `uv run pytest tests/internal_app/test_filesystem_copy.py -q` |
| LUN-OBJ-09 | Implement copy only for S3 storage | HCD-06; OBJ-06/07 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_copy.py` | `uv run pytest tests/internal_app/test_s3_copy.py -q` |
| LUN-OBJ-10 | Add only the accepted byte-range read protocol | HCD-06; OBJ-07 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_object_range_contract.py` | `uv run pytest tests/internal_app/test_object_range_contract.py -q` |
| LUN-OBJ-11 | Implement byte-range reads only for filesystem storage | HCD-06; OBJ-08/10 | `packages/adapters/src/adapters/storage/filesystem.py`; `tests/internal_app/test_filesystem_range.py` | `uv run pytest tests/internal_app/test_filesystem_range.py -q` |
| LUN-OBJ-12 | Implement byte-range reads only for S3 storage | HCD-06; OBJ-09/10 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_range.py` | `uv run pytest tests/internal_app/test_s3_range.py -q` |
| LUN-OBJ-13 | Add only accepted presign request/result protocols | HCD-05/06; PRE-05; OBJ-10 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_presign_contract.py` | `uv run pytest tests/internal_app/test_presign_contract.py -q` |
| LUN-OBJ-14 | Implement presigned GET only for S3 | HCD-05/06; OBJ-12/13 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_presign_get.py` | `uv run pytest tests/internal_app/test_s3_presign_get.py -q` |
| LUN-OBJ-15 | Implement presigned PUT only for S3 | HCD-05/06; OBJ-13/14 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_presign_put.py` | `uv run pytest tests/internal_app/test_s3_presign_put.py -q` |
| LUN-OBJ-16 | Add probe result schema/CLI and measure metadata only with fake S3 | HCD-06; INF-03; OBJ-03 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_metadata.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_metadata.py -q` |
| LUN-OBJ-17 | Extend probe with copy observation only | HCD-06; OBJ-09/16 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_copy.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_copy.py -q` |
| LUN-OBJ-18 | Extend probe with range observation only | HCD-06; OBJ-12/17 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_range.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_range.py -q` |
| LUN-OBJ-19 | Extend probe with presigned GET observation only | HCD-06; OBJ-14/18 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_presign_get.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_presign_get.py -q` |
| LUN-OBJ-20 | Extend probe with presigned PUT observation only | HCD-06; OBJ-15/19 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_presign_put.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_presign_put.py -q` |
| LUN-OBJ-21 | Extend probe with multipart create/upload/complete observation only | HCD-06; OBJ-20 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_multipart.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_multipart.py -q` |
| LUN-OBJ-22 | Extend probe with multipart abort/cleanup observation only | HCD-06; OBJ-21 | `scripts/seaweedfs_capability_probe.py`; `tests/internal_app/test_seaweedfs_probe_abort.py` | `uv run pytest tests/internal_app/test_seaweedfs_probe_abort.py -q` |
| LUN-OBJ-23 | Add only the accepted multipart session protocol after real evidence | HCD-06; HUMAN-SW-01; OBJ-13/21/22 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_multipart_contract.py` | `uv run pytest tests/internal_app/test_multipart_contract.py -q` |
| LUN-OBJ-24 | Implement create/upload/complete multipart only for S3 | HCD-06; HUMAN-SW-01; OBJ-15/23 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_multipart.py` | `uv run pytest tests/internal_app/test_s3_multipart.py -q` |
| LUN-OBJ-25 | Add only the accepted multipart-abort protocol | HCD-06; HUMAN-SW-01; OBJ-23 | `packages/adapters/src/adapters/storage/base.py`; `tests/internal_app/test_multipart_abort_contract.py` | `uv run pytest tests/internal_app/test_multipart_abort_contract.py -q` |
| LUN-OBJ-26 | Implement multipart abort only for S3 | HCD-06; HUMAN-SW-01; OBJ-24/25 | `packages/adapters/src/adapters/storage/s3.py`; `tests/internal_app/test_s3_multipart_abort.py` | `uv run pytest tests/internal_app/test_s3_multipart_abort.py -q` |
| LUN-OBJ-27 | Implement only the accepted content-addressed object-key builder | HCD-06; PRE-05 | `packages/adapters/src/adapters/storage/keys.py`; `tests/internal_app/test_object_keys.py` | `uv run pytest tests/internal_app/test_object_keys.py -q` |
| LUN-OBJ-28 | Implement only accepted logical bucket/collection/retention policies | HCD-06; OBJ-27 | `packages/adapters/src/adapters/storage/policies.py`; `tests/internal_app/test_object_policies.py` | `uv run pytest tests/internal_app/test_object_policies.py -q` |
| LUN-OBJ-29 | Implement a read-only orphan inventory using the exact grace/in-flight definition | HCD-03/06; DB-14/16; OBJ-28 | `packages/adapters/src/adapters/storage/orphans.py`; `tests/internal_app/test_orphan_inventory.py` | `uv run pytest tests/internal_app/test_orphan_inventory.py -q` |
| LUN-OBJ-30 | Implement audited deletion of an explicit approved orphan-ID set; dry-run remains default | HCD-05/06; DB-18; OBJ-29 | `packages/adapters/src/adapters/storage/orphans.py`; `tests/internal_app/test_orphan_cleanup.py` | `uv run pytest tests/internal_app/test_orphan_cleanup.py -q` |

HUMAN-SW-01 is not executable by Luna. An infrastructure operator runs the finished probe against the actual SeaweedFS instance and records raw results at the registry path. Its evidence always retains all seven capability entries with `failed` or `unknown` when observed; production contracts do not expose unsupported operations, or their implementations fail closed exactly as HCD-06 specifies.

### JOB — Redis/RQ execution

The first fixed job kind is `analysis`; no generic “repeat for each kind” task exists. Generation has separate gated IDs.

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-JOB-01 | Add only accepted Redis/RQ dependencies and lock entries | HCD-02/04; PRE-05; DOC-03; DB-01 | `pyproject.toml`; `apps/worker/pyproject.toml`; `uv.lock`; `tests/internal_app/test_worker_dependencies.py` | `uv run pytest tests/internal_app/test_worker_dependencies.py -q` |
| LUN-JOB-02 | Create importable worker/config/entrypoint scaffold with no Redis connection on import | HCD-02/04; JOB-01 | `apps/worker/src/audio_platform_worker/__init__.py`; `apps/worker/src/audio_platform_worker/config.py`; `apps/worker/src/audio_platform_worker/main.py`; `apps/worker/src/audio_platform_worker/tasks/__init__.py`; `tests/internal_app/test_worker_scaffold.py` | `uv run pytest tests/internal_app/test_worker_scaffold.py -q` |
| LUN-JOB-03 | Implement only the approved pure job state-transition function | HCD-04; DB-17; JOB-02 | `verticals/burmese-music/src/burmese_music/application/job_states.py`; `tests/internal_app/test_job_states.py` | `uv run pytest tests/internal_app/test_job_states.py -q` |
| LUN-JOB-04 | Implement DB-first enqueue for the `analysis` job kind only | HCD-04; DB-20; JOB-03 | `verticals/burmese-music/src/burmese_music/application/enqueue_analysis.py`; `packages/adapters/src/adapters/queues/__init__.py`; `packages/adapters/src/adapters/queues/rq.py`; `tests/internal_app/test_enqueue_analysis.py` | `uv run pytest tests/internal_app/test_enqueue_analysis.py -q` |
| LUN-JOB-05 | Implement the RQ entrypoint for `analysis` only, loading truth by job ID | HCD-04; JOB-04; APP-05 | `apps/worker/src/audio_platform_worker/tasks/analysis.py`; `tests/internal_app/test_analysis_worker_task.py` | `uv run pytest tests/internal_app/test_analysis_worker_task.py -q` |
| LUN-JOB-06 | Add Redis progress projection for analysis while PostgreSQL remains authoritative | HCD-04; JOB-05 | `packages/adapters/src/adapters/queues/progress.py`; `tests/internal_app/test_analysis_progress.py` | `uv run pytest tests/internal_app/test_analysis_progress.py -q` |
| LUN-JOB-07 | Implement only accepted analysis cancellation transitions | HCD-04; JOB-05 | `verticals/burmese-music/src/burmese_music/application/cancel_analysis.py`; `tests/internal_app/test_cancel_analysis.py` | `uv run pytest tests/internal_app/test_cancel_analysis.py -q` |
| LUN-JOB-08 | Implement non-billable analysis retry/recovery only | HCD-04; JOB-05 | `verticals/burmese-music/src/burmese_music/application/recover_analysis.py`; `tests/internal_app/test_recover_analysis.py` | `uv run pytest tests/internal_app/test_recover_analysis.py -q` |
| LUN-JOB-09 | Implement only the accepted paid-provider retry decision function; call no provider | HCD-04; HUMAN-VOICE-01 | `verticals/burmese-music/src/burmese_music/application/paid_retry_policy.py`; `tests/internal_app/test_paid_retry_policy.py` | `uv run pytest tests/internal_app/test_paid_retry_policy.py -q` |
| LUN-JOB-10 | Verify Redis execution-loss recovery without restarting or mutating the external Redis service; simulate client/connection loss only | HCD-04/08; INF-02; JOB-06/08 | `tests/internal_app/integration/test_redis_execution_loss_recovery.py` | `uv run pytest tests/internal_app/integration/test_redis_execution_loss_recovery.py -q` |
| LUN-JOB-11 | Verify recovery after restarting only the local worker process; do not restart or manage external Compose services | HCD-04/08; JOB-05/08 | `tests/internal_app/integration/test_worker_restart_recovery.py` | `uv run pytest tests/internal_app/integration/test_worker_restart_recovery.py -q` |
| LUN-JOB-12 | Verify duplicate analysis delivery only | HCD-04; JOB-05 | `tests/internal_app/integration/test_duplicate_analysis_delivery.py` | `uv run pytest tests/internal_app/integration/test_duplicate_analysis_delivery.py -q` |
| LUN-JOB-13 | Implement DB-first enqueue for `generation` only | HCD-04; HUMAN-01; HUMAN-VOICE-01; DB-20; JOB-09 | `verticals/burmese-music/src/burmese_music/application/enqueue_generation.py`; `tests/internal_app/test_enqueue_generation.py` | `uv run pytest tests/internal_app/test_enqueue_generation.py -q` |
| LUN-JOB-14 | Implement the RQ entrypoint for `generation` only | HCD-04; HUMAN-01; HUMAN-VOICE-01; JOB-13; APP-15 | `apps/worker/src/audio_platform_worker/tasks/generation.py`; `tests/internal_app/test_generation_worker_task.py` | `uv run pytest tests/internal_app/test_generation_worker_task.py -q` |

### APP — transport-neutral application services

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-APP-01 | Create application/ports package boundaries and enforce no SQLAlchemy/Redis/RQ/FastAPI/S3-client imports | HCD-01/02/03/04; PRE-05; DOC-05 | `verticals/burmese-music/src/burmese_music/application/__init__.py`; `verticals/burmese-music/src/burmese_music/application/ports/__init__.py`; `tests/internal_app/test_application_boundary.py` | `uv run pytest tests/internal_app/test_application_boundary.py -q` |
| LUN-APP-02 | Implement only accepted `CreateSong` command/result/errors | HCD-03/05; APP-01; DB-13/18/20 | `verticals/burmese-music/src/burmese_music/application/create_song.py`; `tests/internal_app/test_create_song.py` | `uv run pytest tests/internal_app/test_create_song.py -q` |
| LUN-APP-03 | Implement only accepted `ImportCompletedAsset` over a bound upload session; verify/complete object outside the DB transaction, then atomically import | HCD-03/05/06; APP-01; DB-14/16/18/20/21; OBJ-01/04/23/24/25/26 | `verticals/burmese-music/src/burmese_music/application/import_asset.py`; `tests/internal_app/test_import_asset.py` | `uv run pytest tests/internal_app/test_import_asset.py -q` |
| LUN-APP-04 | Implement only accepted `RequestAnalysis` command | HCD-03/04; APP-01; JOB-04 | `verticals/burmese-music/src/burmese_music/application/request_analysis.py`; `tests/internal_app/test_request_analysis.py` | `uv run pytest tests/internal_app/test_request_analysis.py -q` |
| LUN-APP-05 | Implement only accepted `CompleteAnalysis` transaction creating operation result, one output TrackVersion, and artifact links | HCD-03/04; APP-01; DB-14/15/16/17/18/20 | `verticals/burmese-music/src/burmese_music/application/complete_analysis.py`; `tests/internal_app/test_complete_analysis.py` | `uv run pytest tests/internal_app/test_complete_analysis.py -q` |
| LUN-APP-06 | Implement only accepted `SelectActiveVersion` concurrency contract | HCD-03; APP-01; DB-14/18/20 | `verticals/burmese-music/src/burmese_music/application/select_active_version.py`; `tests/internal_app/test_select_active_version.py` | `uv run pytest tests/internal_app/test_select_active_version.py -q` |
| LUN-APP-07 | Implement only accepted `FinalizeVersion` prerequisites and errors | HCD-03; APP-01; DB-14/16/18/19/20 | `verticals/burmese-music/src/burmese_music/application/finalize_version.py`; `tests/internal_app/test_finalize_version.py` | `uv run pytest tests/internal_app/test_finalize_version.py -q` |
| LUN-APP-08 | Implement only accepted `ExportAsset` command/result/errors and authorization intent | HCD-03/05/06; HUMAN-SW-01; APP-01; DB-14/18/20; OBJ-13/14 | `verticals/burmese-music/src/burmese_music/application/export_asset.py`; `tests/internal_app/test_export_asset.py` | `uv run pytest tests/internal_app/test_export_asset.py -q` |
| LUN-APP-09 | Implement only accepted `CreateEvalRun` lifecycle transition | HCD-03/05; APP-01; DB-19/20 | `verticals/burmese-music/src/burmese_music/application/create_eval_run.py`; `tests/internal_app/test_create_eval_run.py` | `uv run pytest tests/internal_app/test_create_eval_run.py -q` |
| LUN-APP-10 | Implement only accepted `SubmitEvalRating` uniqueness/role contract | HCD-03/05; APP-01; DB-19/20 | `verticals/burmese-music/src/burmese_music/application/submit_eval_rating.py`; `tests/internal_app/test_submit_eval_rating.py` | `uv run pytest tests/internal_app/test_submit_eval_rating.py -q` |
| LUN-APP-11 | Implement only accepted `CloseEvalRun` evaluation over every required metric/coverage/rater rule | HCD-03/05; APP-01; DB-19/20; APP-09/10 | `verticals/burmese-music/src/burmese_music/application/close_eval_run.py`; `tests/internal_app/test_close_eval_run.py` | `uv run pytest tests/internal_app/test_close_eval_run.py -q` |
| LUN-APP-12 | Implement only accepted `DiagnoseVersion` command with every claim routed through `DiagnosticPolicy` | HCD-03; APP-01; DB-14/16/19/20 | `verticals/burmese-music/src/burmese_music/application/diagnose_version.py`; `tests/internal_app/test_diagnose_version.py` | `uv run pytest tests/internal_app/test_diagnose_version.py -q` |
| LUN-APP-13 | Implement only accepted immutable evidence query | HCD-03/05; APP-01; DB-19 | `verticals/burmese-music/src/burmese_music/application/query_evidence.py`; `tests/internal_app/test_query_evidence.py` | `uv run pytest tests/internal_app/test_query_evidence.py -q` |
| LUN-APP-14 | Implement only accepted benchmark/profile status query; missing values return unknown | HCD-03; APP-01; DB-19 | `verticals/burmese-music/src/burmese_music/application/query_benchmarks.py`; `tests/internal_app/test_query_benchmarks.py` | `uv run pytest tests/internal_app/test_query_benchmarks.py -q` |
| LUN-APP-15 | Implement only accepted `RequestGeneration` command bound to exact passed evidence/provider/model/use-case IDs | HCD-03/04/05; HUMAN-01; HUMAN-VOICE-01; APP-01; JOB-13 | `verticals/burmese-music/src/burmese_music/application/request_generation.py`; `tests/internal_app/test_request_generation.py` | `uv run pytest tests/internal_app/test_request_generation.py -q` |
| LUN-APP-16 | Implement only the accepted operator list/detail query contract | HCD-03/05/07; APP-01; DB-12 | `verticals/burmese-music/src/burmese_music/application/query_operators.py`; `tests/internal_app/test_query_operators.py` | `uv run pytest tests/internal_app/test_query_operators.py -q` |
| LUN-APP-17 | Implement only the accepted transform-operation list/detail query contract | HCD-03/05/07; APP-01; DB-15 | `verticals/burmese-music/src/burmese_music/application/query_transform_operations.py`; `tests/internal_app/test_query_transform_operations.py` | `uv run pytest tests/internal_app/test_query_transform_operations.py -q` |
| LUN-APP-18 | Implement only the accepted activity list/detail query contract | HCD-03/05/07; APP-01; DB-15 | `verticals/burmese-music/src/burmese_music/application/query_activities.py`; `tests/internal_app/test_query_activities.py` | `uv run pytest tests/internal_app/test_query_activities.py -q` |
| LUN-APP-19 | Implement only the accepted downsampled waveform query over canonical frame positions | HCD-03/07; APP-01; DB-16 | `verticals/burmese-music/src/burmese_music/application/query_waveform.py`; `tests/internal_app/test_query_waveform.py` | `uv run pytest tests/internal_app/test_query_waveform.py -q` |

### API — internal FastAPI ops API

All paths, verbs, DTOs, errors, dependencies, and fixtures come verbatim from accepted HCD-07. The target surfaces are fixed below; no “one endpoint per dispatch” shorthand is used.

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-API-01 | Add only accepted FastAPI/server dependencies and lock entries | HCD-02/07; PRE-05; DOC-02; JOB-01 | `pyproject.toml`; `apps/ops-api/pyproject.toml`; `uv.lock`; `tests/internal_app/test_ops_api_dependencies.py` | `uv run pytest tests/internal_app/test_ops_api_dependencies.py -q` |
| LUN-API-02 | Create app factory/container/lifespan scaffold with no external connection on import | HCD-02/07; API-01; INF-04 | `apps/ops-api/src/audio_platform_ops_api/__init__.py`; `apps/ops-api/src/audio_platform_ops_api/app.py`; `apps/ops-api/src/audio_platform_ops_api/dependencies.py`; `apps/ops-api/src/audio_platform_ops_api/routes/__init__.py`; `tests/internal_app/test_ops_api_scaffold.py` | `uv run pytest tests/internal_app/test_ops_api_scaffold.py -q` |
| LUN-API-03 | Implement operator token verification/identity injection only | HCD-05/07; API-02; DB-12 | `apps/ops-api/src/audio_platform_ops_api/security.py`; `tests/internal_app/test_ops_api_auth.py` | `uv run pytest tests/internal_app/test_ops_api_auth.py -q` |
| LUN-API-04 | Implement operator/correlation audit context middleware only; application commands own atomic append-only audit writes, and middleware opens no transaction | HCD-05/07; API-02/03; DB-18 | `apps/ops-api/src/audio_platform_ops_api/audit.py`; `tests/internal_app/test_ops_api_audit.py` | `uv run pytest tests/internal_app/test_ops_api_audit.py -q` |
| LUN-API-05 | Implement only `GET /api/status` and `GET /api/system/health`, with HCD-05's explicit public/protected/audited classification and HCD-07 DTOs | HCD-05/07; API-02/03/04; INF-05/06/07/12 | `apps/ops-api/src/audio_platform_ops_api/routes/system.py`; `tests/internal_app/test_ops_api_system.py` | `uv run pytest tests/internal_app/test_ops_api_system.py -q` |
| LUN-API-06 | Implement the exact song create/list/detail routes only | HCD-05/07; API-03/04; APP-02; DB-13 | `apps/ops-api/src/audio_platform_ops_api/routes/songs.py`; `tests/internal_app/test_ops_api_songs.py` | `uv run pytest tests/internal_app/test_ops_api_songs.py -q` |
| LUN-API-07 | Implement the exact asset upload-session route only, including capability-gated single/multipart transfer instructions | HCD-05/06/07; HUMAN-SW-01; API-03/04; DB-21; OBJ-13/15/23/24/25/26 | `apps/ops-api/src/audio_platform_ops_api/routes/upload_sessions.py`; `tests/internal_app/test_ops_api_upload_session.py` | `uv run pytest tests/internal_app/test_ops_api_upload_session.py -q` |
| LUN-API-08 | Implement the exact completed-upload import route only | HCD-05/06/07; HUMAN-SW-01; API-03/04; APP-03 | `apps/ops-api/src/audio_platform_ops_api/routes/assets.py`; `tests/internal_app/test_ops_api_asset_import.py` | `uv run pytest tests/internal_app/test_ops_api_asset_import.py -q` |
| LUN-API-09 | Implement the exact analysis-request route only | HCD-05/07; API-03/04; APP-04 | `apps/ops-api/src/audio_platform_ops_api/routes/analysis.py`; `tests/internal_app/test_ops_api_analysis.py` | `uv run pytest tests/internal_app/test_ops_api_analysis.py -q` |
| LUN-API-10 | Implement the exact job list/detail routes only | HCD-05/07; API-03; DB-17 | `apps/ops-api/src/audio_platform_ops_api/routes/jobs.py`; `tests/internal_app/test_ops_api_jobs_query.py` | `uv run pytest tests/internal_app/test_ops_api_jobs_query.py -q` |
| LUN-API-11 | Add the exact cancel/retry actions to the existing job router only | HCD-04/05/07; API-04/10; JOB-07/08/09 | `apps/ops-api/src/audio_platform_ops_api/routes/jobs.py`; `tests/internal_app/test_ops_api_job_actions.py` | `uv run pytest tests/internal_app/test_ops_api_job_actions.py -q` |
| LUN-API-12 | Implement the exact version graph/select/finalize/export routes only | HCD-05/07; API-03/04; APP-06/07/08; DB-14/16 | `apps/ops-api/src/audio_platform_ops_api/routes/versions.py`; `tests/internal_app/test_ops_api_versions.py` | `uv run pytest tests/internal_app/test_ops_api_versions.py -q` |
| LUN-API-13 | Implement the exact diagnosis route only | HCD-05/07; API-03/04; APP-12 | `apps/ops-api/src/audio_platform_ops_api/routes/diagnosis.py`; `tests/internal_app/test_ops_api_diagnosis.py` | `uv run pytest tests/internal_app/test_ops_api_diagnosis.py -q` |
| LUN-API-14 | Implement the exact eval-run create/list/detail/close routes only | HCD-05/07; API-03/04; APP-09/11 | `apps/ops-api/src/audio_platform_ops_api/routes/eval_runs.py`; `tests/internal_app/test_ops_api_eval_runs.py` | `uv run pytest tests/internal_app/test_ops_api_eval_runs.py -q` |
| LUN-API-15 | Implement the exact rating submission route only | HCD-05/07; API-03/04; APP-10 | `apps/ops-api/src/audio_platform_ops_api/routes/ratings.py`; `tests/internal_app/test_ops_api_ratings.py` | `uv run pytest tests/internal_app/test_ops_api_ratings.py -q` |
| LUN-API-16 | Implement the exact immutable evidence query/export routes only | HCD-05/07; API-03; APP-13 | `apps/ops-api/src/audio_platform_ops_api/routes/evidence.py`; `tests/internal_app/test_ops_api_evidence.py` | `uv run pytest tests/internal_app/test_ops_api_evidence.py -q` |
| LUN-API-17 | Implement the exact benchmark/profile status routes only | HCD-05/07; API-03; APP-14 | `apps/ops-api/src/audio_platform_ops_api/routes/benchmarks.py`; `tests/internal_app/test_ops_api_benchmarks.py` | `uv run pytest tests/internal_app/test_ops_api_benchmarks.py -q` |
| LUN-API-18 | Implement the exact generation-request route only | HCD-05/07; HUMAN-01; HUMAN-VOICE-01; API-03/04; APP-15 | `apps/ops-api/src/audio_platform_ops_api/routes/generation.py`; `tests/internal_app/test_ops_api_generation.py` | `uv run pytest tests/internal_app/test_ops_api_generation.py -q` |
| LUN-API-19 | Register the accepted non-generation routers behind the approved auth/audit middleware only | HCD-05/07; API-03/04/05/06/07/08/09/10/11/12/13/14/15/16/17/24/25/26/27/28/29 | `apps/ops-api/src/audio_platform_ops_api/routes/__init__.py`; `apps/ops-api/src/audio_platform_ops_api/app.py`; `tests/internal_app/test_ops_api_router_registry.py` | `uv run pytest tests/internal_app/test_ops_api_router_registry.py -q` |
| LUN-API-20 | Generate and freeze the non-generation OpenAPI artifact only | HCD-07; API-19 | `apps/ops-api/openapi.json`; `scripts/generate_ops_openapi.py`; `tests/internal_app/test_openapi_snapshot.py` | `uv run pytest tests/internal_app/test_openapi_snapshot.py -q` |
| LUN-API-21 | Add deterministic OpenAPI drift checking only | HCD-07; API-20 | `scripts/check_ops_openapi.py`; `tests/internal_app/test_openapi_drift.py`; `.github/workflows/ci.yml` | `uv run pytest tests/internal_app/test_openapi_drift.py -q` |
| LUN-API-22 | Register the generation router only after its human gates | HCD-07; HUMAN-01; HUMAN-VOICE-01; API-18/19 | `apps/ops-api/src/audio_platform_ops_api/routes/__init__.py`; `apps/ops-api/src/audio_platform_ops_api/app.py`; `tests/internal_app/test_ops_api_generation_registry.py` | `uv run pytest tests/internal_app/test_ops_api_generation_registry.py -q` |
| LUN-API-23 | Refresh the frozen OpenAPI artifact for the registered generation route only | HCD-07; HUMAN-01; HUMAN-VOICE-01; API-20/21/22 | `apps/ops-api/openapi.json`; `tests/internal_app/test_openapi_generation_extension.py` | `uv run pytest tests/internal_app/test_openapi_generation_extension.py -q` |
| LUN-API-24 | Implement the exact `/api/operators` list/detail routes only | HCD-05/07; API-03/04; APP-16 | `apps/ops-api/src/audio_platform_ops_api/routes/operators.py`; `tests/internal_app/test_ops_api_operators.py` | `uv run pytest tests/internal_app/test_ops_api_operators.py -q` |
| LUN-API-25 | Implement the exact `/api/operations` list/detail routes over canonical transform operations only | HCD-05/07; API-03/04; APP-17 | `apps/ops-api/src/audio_platform_ops_api/routes/operations.py`; `tests/internal_app/test_ops_api_operations.py` | `uv run pytest tests/internal_app/test_ops_api_operations.py -q` |
| LUN-API-26 | Implement the exact `/api/activities` list/detail routes only | HCD-05/07; API-03/04; APP-18 | `apps/ops-api/src/audio_platform_ops_api/routes/activities.py`; `tests/internal_app/test_ops_api_activities.py` | `uv run pytest tests/internal_app/test_ops_api_activities.py -q` |
| LUN-API-27 | Add only `GET /api/system/providers` to the existing system router; read accepted configuration/evidence and call no provider | HCD-05/07; API-05; APP-14 | `apps/ops-api/src/audio_platform_ops_api/routes/system.py`; `tests/internal_app/test_ops_api_system_providers.py` | `uv run pytest tests/internal_app/test_ops_api_system_providers.py -q` |
| LUN-API-28 | Add only `GET /api/system/storage` to the existing system router with redacted capability/config status | HCD-05/06/07; HUMAN-SW-01; API-27; INF-07 | `apps/ops-api/src/audio_platform_ops_api/routes/system.py`; `tests/internal_app/test_ops_api_system_storage.py` | `uv run pytest tests/internal_app/test_ops_api_system_storage.py -q` |
| LUN-API-29 | Add only `GET /api/assets/{asset_id}/waveform` to the existing asset router | HCD-05/07; API-08; APP-19 | `apps/ops-api/src/audio_platform_ops_api/routes/assets.py`; `tests/internal_app/test_ops_api_waveform.py` | `uv run pytest tests/internal_app/test_ops_api_waveform.py -q` |

### WEB — React operations console

HCD-07 must accept pnpm and every command below or revise these rows before acceptance.

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-WEB-01 | Add only accepted React/Vite/router/test dependencies and lockfile | HCD-02/07; PRE-05; DOC-04 | `apps/ops-web/package.json`; `apps/ops-web/pnpm-lock.yaml`; `apps/ops-web/tsconfig.json`; `apps/ops-web/vite.config.ts`; `apps/ops-web/scripts/verify-toolchain.mjs`; `apps/ops-web/scripts/verify-toolchain.test.mjs` | `pnpm --dir apps/ops-web exec node --test scripts/verify-toolchain.test.mjs` |
| LUN-WEB-02 | Create one blank app shell plus the accepted glob-based feature route registry; later features never edit shared routing files | HCD-07; WEB-01 | `apps/ops-web/index.html`; `apps/ops-web/src/main.tsx`; `apps/ops-web/src/app/App.tsx`; `apps/ops-web/src/app/routes.tsx`; `apps/ops-web/src/app/App.test.tsx` | `pnpm --dir apps/ops-web test --run src/app/App.test.tsx` |
| LUN-WEB-03 | Generate typed API client and deterministic regeneration script | HCD-07; API-20; WEB-01 | `apps/ops-web/src/api/generated.ts`; `apps/ops-web/scripts/generate-api-client.mjs`; `apps/ops-web/src/api/generated.test.ts` | `pnpm --dir apps/ops-web test --run src/api/generated.test.ts` |
| LUN-WEB-04 | Implement the accepted operator session/access shell using the fixed storage policy | HCD-05/07; API-03; WEB-02/03 | `apps/ops-web/src/features/session/SessionGate.tsx`; `apps/ops-web/src/features/session/SessionGate.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/session/SessionGate.test.tsx` |
| LUN-WEB-05 | Implement the system health/provider/storage dashboard page only | HCD-07; API-05/27/28; WEB-03/04 | `apps/ops-web/src/features/system/SystemStatus.tsx`; `apps/ops-web/src/features/system/SystemStatus.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/system/SystemStatus.test.tsx` |
| LUN-WEB-06 | Implement song list page only | HCD-07; API-06; WEB-03/04 | `apps/ops-web/src/features/songs/SongList.tsx`; `apps/ops-web/src/features/songs/SongList.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/songs/SongList.test.tsx` |
| LUN-WEB-07 | Implement song detail/version list page only; no DAG | HCD-07; API-06/12; WEB-03/04 | `apps/ops-web/src/features/songs/SongDetail.tsx`; `apps/ops-web/src/features/songs/SongDetail.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/songs/SongDetail.test.tsx` |
| LUN-WEB-08 | Implement read-only version DAG component only | HCD-07; API-12; WEB-07 | `apps/ops-web/src/features/versions/VersionDag.tsx`; `apps/ops-web/src/features/versions/VersionDag.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/versions/VersionDag.test.tsx` |
| LUN-WEB-09 | Implement upload-session acquisition UI only | HCD-05/06/07; API-07; WEB-03/04 | `apps/ops-web/src/features/uploads/UploadSession.tsx`; `apps/ops-web/src/features/uploads/UploadSession.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/uploads/UploadSession.test.tsx` |
| LUN-WEB-10 | Implement direct upload/progress/integrity UI only against fixed upload-session DTO | HCD-05/06/07; WEB-09 | `apps/ops-web/src/features/uploads/UploadTransfer.tsx`; `apps/ops-web/src/features/uploads/UploadTransfer.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/uploads/UploadTransfer.test.tsx` |
| LUN-WEB-11 | Implement completed-upload import action only | HCD-07; API-08; WEB-10 | `apps/ops-web/src/features/uploads/CompleteImport.tsx`; `apps/ops-web/src/features/uploads/CompleteImport.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/uploads/CompleteImport.test.tsx` |
| LUN-WEB-12 | Implement analysis-request action only | HCD-07; API-09; WEB-07 | `apps/ops-web/src/features/analysis/RequestAnalysis.tsx`; `apps/ops-web/src/features/analysis/RequestAnalysis.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/analysis/RequestAnalysis.test.tsx` |
| LUN-WEB-13 | Implement job list page only | HCD-07; API-10; WEB-03/04 | `apps/ops-web/src/features/jobs/JobList.tsx`; `apps/ops-web/src/features/jobs/JobList.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/jobs/JobList.test.tsx` |
| LUN-WEB-14 | Implement job detail/actions page only | HCD-04/07; API-10/11; WEB-13 | `apps/ops-web/src/features/jobs/JobDetail.tsx`; `apps/ops-web/src/features/jobs/JobDetail.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/jobs/JobDetail.test.tsx` |
| LUN-WEB-15 | Implement read-only asset metadata inspector only | HCD-05/07; API-08/12; WEB-03/04 | `apps/ops-web/src/features/assets/AssetInspector.tsx`; `apps/ops-web/src/features/assets/AssetInspector.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/assets/AssetInspector.test.tsx` |
| LUN-WEB-16 | Implement waveform component only from the fixed downsampled-data DTO | HCD-07; API-29; WEB-15 | `apps/ops-web/src/features/assets/Waveform.tsx`; `apps/ops-web/src/features/assets/Waveform.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/assets/Waveform.test.tsx` |
| LUN-WEB-17 | Implement diagnosis view only | HCD-07; API-13; WEB-03/04 | `apps/ops-web/src/features/diagnosis/DiagnosisView.tsx`; `apps/ops-web/src/features/diagnosis/DiagnosisView.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/diagnosis/DiagnosisView.test.tsx` |
| LUN-WEB-18 | Implement eval-run list/detail view only; no rating form | HCD-05/07; API-14; WEB-03/04 | `apps/ops-web/src/features/evals/EvalRuns.tsx`; `apps/ops-web/src/features/evals/EvalRuns.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/evals/EvalRuns.test.tsx` |
| LUN-WEB-19 | Implement rating form only | HCD-05/07; API-15; WEB-18 | `apps/ops-web/src/features/evals/RatingForm.tsx`; `apps/ops-web/src/features/evals/RatingForm.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/evals/RatingForm.test.tsx` |
| LUN-WEB-20 | Implement immutable evidence view/export action only | HCD-05/07; API-16; WEB-03/04 | `apps/ops-web/src/features/evidence/EvidenceView.tsx`; `apps/ops-web/src/features/evidence/EvidenceView.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/evidence/EvidenceView.test.tsx` |
| LUN-WEB-21 | Implement benchmark/profile status page only; unknown stays unknown | HCD-07; API-17; WEB-03/04 | `apps/ops-web/src/features/benchmarks/BenchmarkStatus.tsx`; `apps/ops-web/src/features/benchmarks/BenchmarkStatus.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/benchmarks/BenchmarkStatus.test.tsx` |
| LUN-WEB-22 | Implement generation-request page only | HCD-05/07; HUMAN-01; HUMAN-VOICE-01; API-18; WEB-04/23 | `apps/ops-web/src/features/generation/RequestGeneration.tsx`; `apps/ops-web/src/features/generation/RequestGeneration.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/generation/RequestGeneration.test.tsx` |
| LUN-WEB-23 | Refresh the generated API client for the generation contract only | HCD-07; HUMAN-01; HUMAN-VOICE-01; API-23; WEB-03 | `apps/ops-web/src/api/generated.ts`; `apps/ops-web/src/api/generated-generation.test.ts` | `pnpm --dir apps/ops-web test --run src/api/generated-generation.test.ts` |
| LUN-WEB-24 | Implement operator list/detail page only | HCD-05/07; API-24; WEB-03/04 | `apps/ops-web/src/features/operators/Operators.tsx`; `apps/ops-web/src/features/operators/Operators.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/operators/Operators.test.tsx` |
| LUN-WEB-25 | Implement transform-operation list/detail page only | HCD-05/07; API-25; WEB-03/04 | `apps/ops-web/src/features/operations/Operations.tsx`; `apps/ops-web/src/features/operations/Operations.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/operations/Operations.test.tsx` |
| LUN-WEB-26 | Implement activity timeline/list page only | HCD-05/07; API-26; WEB-03/04 | `apps/ops-web/src/features/activities/Activities.tsx`; `apps/ops-web/src/features/activities/Activities.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/activities/Activities.test.tsx` |

### OPS — end-to-end, recovery, security, and operations

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-OPS-01 | Fake-backed backend E2E: create song→import asset→request/complete analysis→observe one version/artifacts | HCD-03/04/07; APP-02/03/04/05; API-06/08/09/10/12; JOB-04/05 | `tests/internal_app/e2e/test_backend_thin_slice_fake.py`; `tests/internal_app/fixtures/fake_analysis_result.json` | `uv run pytest tests/internal_app/e2e/test_backend_thin_slice_fake.py -q` |
| LUN-OPS-02 | Run the same backend thin slice twice against the already-running external Compose project `v2` at `D:/Data/Docker/citylink/v2/docker-compose.yml` for idempotency; use isolated synthetic fixture data and no Compose lifecycle operation | HCD-08; INF-08; DB-20; OBJ-28; JOB-05; OPS-01/15 | `tests/internal_app/e2e/test_backend_thin_slice_docker.py` | `uv run pytest tests/internal_app/e2e/test_backend_thin_slice_docker.py -q` |
| LUN-OPS-03 | Browser E2E for login→song→upload→analysis→job/version only | HCD-05/07/08; WEB-04/06/07/09/10/11/12/13/14; OPS-02/16 | `apps/ops-web/e2e/thin-slice.spec.ts`; `apps/ops-web/playwright.config.ts` | `pnpm --dir apps/ops-web exec playwright test e2e/thin-slice.spec.ts` |
| LUN-OPS-04 | Verify restart of only the local API process during the fixed thin slice; do not restart or manage external Compose services | HCD-08; OPS-02/15 | `tests/internal_app/e2e/test_api_restart.py` | `uv run pytest tests/internal_app/e2e/test_api_restart.py -q` |
| LUN-OPS-05 | Verify restart of only the local worker process during analysis; do not restart or manage external Compose services | HCD-04/08; JOB-11; OPS-02/15 | `tests/internal_app/e2e/test_worker_restart.py` | `uv run pytest tests/internal_app/e2e/test_worker_restart.py -q` |
| LUN-OPS-06 | Verify simulated Redis execution loss while PostgreSQL job truth survives; do not restart or mutate the external Redis container | HCD-04/08; JOB-10; OPS-02/15 | `tests/internal_app/e2e/test_redis_execution_loss.py` | `uv run pytest tests/internal_app/e2e/test_redis_execution_loss.py -q` |
| LUN-OPS-07 | Verify orphan inventory/dry-run/approved cleanup only with crash residue | HCD-06/08; OBJ-29/30; OPS-02 | `tests/internal_app/e2e/test_orphan_recovery.py` | `uv run pytest tests/internal_app/e2e/test_orphan_recovery.py -q` |
| LUN-OPS-08 | Automate approved backup/restore drill using synthetic fixtures only | HCD-08; OPS-02 | `scripts/internal_app_backup_restore_drill.py`; `tests/internal_app/test_backup_restore_drill.py` | `uv run pytest tests/internal_app/test_backup_restore_drill.py -q` |
| LUN-OPS-09 | Add API structured request/operator/operation context and redaction only | HCD-05/08; API-04 | `apps/ops-api/src/audio_platform_ops_api/logging.py`; `tests/internal_app/test_ops_api_logging.py` | `uv run pytest tests/internal_app/test_ops_api_logging.py -q` |
| LUN-OPS-10 | Add worker structured job/operation context and redaction only | HCD-05/08; JOB-05 | `apps/worker/src/audio_platform_worker/logging.py`; `tests/internal_app/test_worker_logging.py` | `uv run pytest tests/internal_app/test_worker_logging.py -q` |
| LUN-OPS-11 | Verify correlation IDs survive API→enqueue→worker only | HCD-08; OPS-09/10 | `tests/internal_app/e2e/test_log_correlation.py` | `uv run pytest tests/internal_app/e2e/test_log_correlation.py -q` |
| LUN-OPS-12 | Add API upload/auth/CORS/CSRF/secret regression tests from the exact threat checklist | HCD-05/08; API-03/07/08 | `tests/internal_app/security/test_ops_api_security.py` | `uv run pytest tests/internal_app/security/test_ops_api_security.py -q` |
| LUN-OPS-13 | Add web session/upload/secret regression tests from the exact threat checklist | HCD-05/08; WEB-04/09/10/11 | `apps/ops-web/src/security/security-regressions.test.tsx` | `pnpm --dir apps/ops-web test --run src/security/security-regressions.test.tsx` |
| LUN-OPS-14 | Write the accepted deployment/startup/health-check runbook only; human approvals remain unchecked | HCD-08; OPS-04/05/06/07/08/11/12/13 | `docs/runbooks/internal-app-deploy.md`; `tests/internal_app/test_internal_app_deploy_runbook.py` | `uv run pytest tests/internal_app/test_internal_app_deploy_runbook.py -q` |
| LUN-OPS-15 | Implement the approved pytest fixture for the already-running external Compose project `v2`: health-wait, isolated synthetic fixture setup, and test-process cleanup only; never start, stop, recreate, or remove external services | HCD-05/08; INF-08; API-19; JOB-05 | `tests/internal_app/e2e/conftest.py`; `tests/internal_app/e2e/test_backend_harness.py` | `uv run pytest tests/internal_app/e2e/test_backend_harness.py -q` |
| LUN-OPS-16 | Implement the approved Playwright web/API lifecycle and synthetic operator fixture only | HCD-05/07/08; API-19; WEB-02/04; OPS-15 | `apps/ops-web/e2e/fixtures.ts`; `apps/ops-web/e2e/harness.spec.ts` | `pnpm --dir apps/ops-web exec playwright test e2e/harness.spec.ts` |
| LUN-OPS-17 | Write the accepted rollback/data-compatibility runbook only; destructive commands require explicit scoped verification | HCD-08; OPS-08/14 | `docs/runbooks/internal-app-rollback.md`; `tests/internal_app/test_internal_app_rollback_runbook.py` | `uv run pytest tests/internal_app/test_internal_app_rollback_runbook.py -q` |
| LUN-OPS-18 | Implement the synthetic rollback rehearsal checker only | HCD-08; OPS-15/17 | `scripts/rehearse_internal_app_rollback.py`; `tests/internal_app/test_rollback_rehearsal.py` | `uv run pytest tests/internal_app/test_rollback_rehearsal.py -q` |

### PH2 — conditional performer/QC tasks

Every row requires HUMAN-01 accepted. Rights/performer rows also require the exact human policy named in HCD-05; tests use synthetic identities/audio metadata only.

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-PH2-01 | Add accepted QC schema/model migration only | HUMAN-01; HCD-03; DB-11; DB-21 | `infra/postgres/alembic/versions/0011_qc_results.py`; `verticals/burmese-music/src/burmese_music/persistence/models/qc.py`; `tests/internal_app/test_schema_qc.py` | `uv run pytest tests/internal_app/test_schema_qc.py -q` |
| LUN-PH2-02 | Implement accepted QC repository/application command only | HUMAN-01; APP-01; PH2-01; DB-20 | `verticals/burmese-music/src/burmese_music/application/ports/qc.py`; `verticals/burmese-music/src/burmese_music/persistence/repositories/qc.py`; `verticals/burmese-music/src/burmese_music/application/submit_qc.py`; `tests/internal_app/test_submit_qc.py` | `uv run pytest tests/internal_app/test_submit_qc.py -q` |
| LUN-PH2-03 | Implement only `POST /api/qc` with the accepted `QcResult` DTO | HUMAN-01; HCD-05/07; PH2-02 | `apps/ops-api/src/audio_platform_ops_api/routes/qc.py`; `tests/internal_app/test_ops_api_qc.py` | `uv run pytest tests/internal_app/test_ops_api_qc.py -q` |
| LUN-PH2-04 | Implement QC workbench page only | HUMAN-01; HCD-07; PH2-03 | `apps/ops-web/src/features/qc/QcWorkbench.tsx`; `apps/ops-web/src/features/qc/QcWorkbench.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/qc/QcWorkbench.test.tsx` |
| LUN-PH2-05 | Add accepted performer-task schema/application slice only | HUMAN-01; HCD-03/05; APP-01; DB-11; DB-20; PH2-01 | `infra/postgres/alembic/versions/0012_performer_tasks.py`; `verticals/burmese-music/src/burmese_music/persistence/models/performer_tasks.py`; `verticals/burmese-music/src/burmese_music/application/performer_tasks.py`; `tests/internal_app/test_performer_tasks.py` | `uv run pytest tests/internal_app/test_performer_tasks.py -q` |
| LUN-PH2-06 | Implement only `GET /api/performers/tasks` with the accepted page DTO | HUMAN-01; HCD-05/07; PH2-05 | `apps/ops-api/src/audio_platform_ops_api/routes/performer_tasks.py`; `tests/internal_app/test_ops_api_performer_tasks.py` | `uv run pytest tests/internal_app/test_ops_api_performer_tasks.py -q` |
| LUN-PH2-07 | Implement performer-task page only | HUMAN-01; HCD-07; PH2-06 | `apps/ops-web/src/features/performers/PerformerTasks.tsx`; `apps/ops-web/src/features/performers/PerformerTasks.test.tsx` | `pnpm --dir apps/ops-web test --run src/features/performers/PerformerTasks.test.tsx` |

### PILOT — conditional Phase 2.5 limited production

| ID | Deliverable | Gates / predecessors | Exact writes | Targeted command |
| --- | --- | --- | --- | --- |
| LUN-PILOT-01 | Validate HCD-08's exact `pilot/manifests/phase2_5.jsonl` schema in dry-run only; test with a synthetic manifest | HCD-08 | `scripts/validate_pilot_manifest.py`; `tests/internal_app/test_pilot_manifest.py` | `uv run pytest tests/internal_app/test_pilot_manifest.py -q` |
| LUN-PILOT-02 | Implement resumable/idempotent import only when HUMAN-PILOT-01 binds the exact manifest hash, operator, window, and output destination | HUMAN-01; HUMAN-PILOT-01; HCD-05/08; PILOT-01; OPS-02 | `scripts/import_pilot_manifest.py`; `tests/internal_app/test_pilot_import.py` | `uv run pytest tests/internal_app/test_pilot_import.py -q` |
| LUN-PILOT-03 | Generate the HCD-08 operations-report schema at its exact runtime output URI from measured DB/job/evidence records; missing values are `unknown` | HUMAN-01; HUMAN-PILOT-01; HCD-08; PILOT-02 | `scripts/report_pilot_operations.py`; `tests/internal_app/test_pilot_report.py` | `uv run pytest tests/internal_app/test_pilot_report.py -q` |
| LUN-PILOT-04 | Export the HCD-08 immutable-evidence schema at its exact runtime output URI, bound to provider/model/use-case IDs and manifest hash | HUMAN-01; HUMAN-PILOT-01; HCD-03/08; APP-13; PILOT-02 | `scripts/export_pilot_evidence.py`; `tests/internal_app/test_pilot_evidence_export.py` | `uv run pytest tests/internal_app/test_pilot_evidence_export.py -q` |

## Required target coverage

| Target requirement | Task IDs |
| --- | --- |
| operators, songs | DB-04/05/12/13 |
| assets, track_versions, version_assets | DB-06/14 |
| version_lifecycle and active-version projection | DB-06/14; APP-06/07; API-12 |
| upload_sessions | DB-21; APP-03; API-07/08; WEB-09/10/11 |
| transform_operations, operation_inputs, activities | DB-07/15 |
| analysis_artifacts, version_artifacts | DB-08/16 |
| jobs, audit_events | DB-09/17/18 |
| eval runs, ratings, objectives, evidence | DB-10/11/19; APP-09/10/11/13 |
| system health/providers/storage | API-05/27/28; WEB-05 |
| analysis | APP-04/05; JOB-04/05; API-09; WEB-12 |
| diagnosis | APP-12; API-13; WEB-17 |
| evidence | APP-13; API-16; WEB-20 |
| benchmarks | APP-14; API-17; WEB-21 |
| generation | APP-15; JOB-13/14; API-18/22/23; WEB-22/23; HUMAN-VOICE-01 |
| operators | APP-16; API-24; WEB-24 |
| `/api/operations` over canonical transform operations | APP-17; API-25; WEB-25 |
| activities | APP-18; API-26; WEB-26 |
| waveform | APP-19; API-29; WEB-16 |

## Dependency summary

1. PRE-01 → PRE-05.
2. HCD-01 authorizes scope; HCD-02–08 freeze exact contracts.
3. INF-01/02/03 correspond to HCD-03/04/06 respectively; runtime probes do not depend on ops-api.
4. DB and OBJ may proceed in parallel after their gates; APP depends on their exact repository/port tasks.
5. The first thin slice is song + completed asset + analysis job + one output version/artifacts.
6. API depends on APP/JOB leaf IDs; WEB depends on exact API IDs and frozen OpenAPI.
7. OPS-01/02 are backend E2E and do not depend on WEB; OPS-03 is the separate browser E2E.
8. PH2 depends on HUMAN-01. Real PILOT execution also depends on HUMAN-PILOT-01. Generation additionally depends on HUMAN-VOICE-01.

## Validation

Every task starts with:

```bash
make preflight
```

On the current Windows host `make` is not on `PATH` and WSL does not contain `uv`. Run this exact PowerShell-native equivalent as separate commands and record every exit code:

```powershell
uv --version
git status --short
uv lock --check
uv sync --locked
uv run python -c "import sys; print('python:', sys.version.split()[0])"
uv run apx status
uv run apx specs
```

Every implementation task then runs its table command, followed by:

```bash
make check
```

On that Windows host, use the exact full-check equivalents below and record the mismatch rather than claiming `make check` ran:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright packages verticals tools apps
uv run pytest tests/test_boundary.py tests/test_vocabulary.py -q
uv run pytest -q
```

Record each of those five commands and its own exit code. The `Full-check aggregate` is `0` only when all five exit codes are `0`; any non-zero command makes the aggregate non-zero and the task cannot be `complete`.

Docker tasks must first verify every affected resource has Compose label `com.docker.compose.project=v2` and matches the HCD-08 allowlist for the external project at `D:/Data/Docker/citylink/v2/docker-compose.yml`. All Docker operations in this plan are read-only: never run `up`, `down`, `down -v`, recreate, remove, prune, or mutate the external containers, networks, volumes, databases, buckets, or credentials. Use fresh synthetic data only where a contract explicitly permits it; do not inspect or mutate unrelated host containers.

## Human/data blockers

- Current checker result: HCD-01 through HCD-08 are accepted. HUMAN-SW-01/HUMAN-01/HUMAN-VOICE-01/HUMAN-PILOT-01 remain `pending`; no row may cross a pending gate.
- Real SeaweedFS capability observations.
- Burmese native-speaker ratings, coverage, and calibration.
- Exact provider/model/use-case benchmark evidence and synthetic-voice performer consent.
- Exact 20–100-song selection from the authorized `D:/Music/MM` root, manifest hash, run window, output destinations, auditory QC, and pilot go/no-go.

## Decision log

- 2026-08-27: Plan number 0003 selected because 0002 is occupied.
- 2026-08-27: During initial decomposition no ADR number was reserved; 0025 was then free. HCD authoring subsequently allocated ADR-0025 through ADR-0032.
- 2026-08-27: Architecture, dependency, schema, HTTP/UX, security, retry, retention, provider capability, and phase-gate decisions assigned to Sol/humans, never Luna.
- 2026-08-27: The user-designated external Compose project `v2` at `D:/Data/Docker/citylink/v2/docker-compose.yml` is the only runtime infrastructure source for this upgrade; repository `infra/compose.yaml` is not an execution or write target.
- 2026-08-27: Concrete candidate paths and commands fixed in this plan. A different accepted choice requires a plan revision and another Luna reader test.
- 2026-08-27: Per-task result files replace shared progress edits.
- 2026-08-27: Docker limited to accepted project/allowlist; human/live evidence cannot be synthesized.
- 2026-08-27: PRE-01–PRE-06 completed; baseline/evidence inventories, gate checker, and write-state checker all pass their targeted and full checks.
- 2026-08-27: Sol accepted HCD-02 runtime, HCD-03 data, and HCD-07 API/web through ADR-0026/0027/0031 and hash-protected contracts. The repository owner accepted HCD-01's intranet-only scope through ADR-0025 and directed HCD-04/05/06/08 to use the contracts' fail-closed best practices; all eight HCDs are accepted.
- 2026-08-27: The repository owner authorized `D:/Music/MM` as the external read-only Burmese music source root. The observed 1,431 MP3 files still require exact selection and hashing into a validated manifest; directory authorization does not fabricate ratings, voice consent, SeaweedFS capability observations, or pilot run approval.
- 2026-08-27: A fresh-reader audit found semantic gaps behind mechanically valid gates. Sol repaired factory/settings invocation, lifecycle/asset-link ownership, upload-session persistence, application signatures, auth/audit ownership, job retry semantics, capability-wide Seaweed acceptance, system/waveform routes, feature-owned web routing, and external Compose drift fingerprints before revalidation.
- 2026-08-28: Post-repair audit hardening bound upload writes to the session owner as well as the capability token, kept source imports and filesystem copies streaming, enforced the 2 GiB object limit and hash/size idempotency at both storage byte/file entry points, preserved ingestion TTL metadata for S3 file uploads, and made malformed persisted multipart state fail closed. The Phase 2 migration rows now explicitly depend on the preceding migration chain.

## Results / follow-ups

- First independent Luna reader test rejected the initial draft for non-leaf rows, prose-only acceptance, missing test/write paths, ad-hoc gate state, incomplete API/schema coverage, and inconsistent dependencies.
- Second independent Luna reader test confirmed unique/acyclic IDs but rejected incomplete gate metadata, unordered shared writes, missing operators/operations/activities surfaces, operation-name ambiguity, Windows preflight gaps, and unspecified E2E/pilot lifecycle inputs.
- This revision adds the contract schema, machine-verifiable PRE evidence, shared-write ordering, canonical `transform_operations`, scoped AGENTS/boundary tasks, missing surfaces, Windows commands, fixed E2E lifecycle tasks, and pilot authorization/output contracts.
- Post-repair local checklist and machine validation passed. A requested final independent reader rerun did not return because the agent quota was exhausted, so this revision does not claim an independent post-repair `PASS`.
