# Known technical debt / observed blockers

只记录真实观察到的债务，不记录假想未来问题。

## Critical before v1.5 implementation

- Uploaded working tree deletes `packages/adapters/src/adapters/runtime/` while API/worker/tests still import it.
  Owner: P0-00/P0-01. Must restore or replace the shared runtime contract atomically.

- Root `CLAUDE.md` is intentionally present, but
  `tests/test_codex_harness.py::test_codex_distribution_has_no_claude_specific_root_manual`
  still asserts that it must not exist.
  Owner: P0-01. Resolve instruction policy and update the executable invariant.

## Existing architecture debt

- `LibraryService` remains ~2,360 LOC and compatibility repository ~3,303 LOC.
- Analysis/generation/ingestion paths still contain compatibility `service.repository.*` access.
- Scoped ArtifactRepository exists but historical debt records indicate the artifact path is not fully wired.
- `TemporalStageStarter` legacy bridge remains in adapters/tests even though internal app runtime is PostgreSQL + RQ.
  v1.5 must not expand Temporal usage.

## Empirical / human blockers

- Real Burmese/native-speaker evaluation protocols and data remain incomplete.
- Provider/model promotion, synthetic voice, rights/consent and production capability claims remain evidence-gated.

## Packaging debt

The uploaded `.7z` contains ignored local material such as `.env`, `.venv`, `.git`, `.codegraph` and `runtime`.
The v1.5 review/source package must use allowlist/git-archive semantics and exclude these by construction.
