# Phase 2/3 technical-debt reduction

Status: active
Owner: Codex + product/operations decisions

## Goal

Move the scaffold toward the later-phase runtime without weakening the Phase-0
evidence, rights and platform/vertical boundaries. This plan separates work that
can be implemented and verified locally from work that requires real evaluation
data, product policy or an operational choice.

## Decision boundary

The first implementation slice is the platform foundation:

- a durable storage seam for immutable records and object payloads;
- the short-stage workflow/event seam described by ADR-0005;
- local Docker-compatible integration tests and operational documentation.

The slice deliberately does not bind a production MIR checkpoint, invent
Burmese-language model scores, or claim a production identity/billing policy.
It does provide a dependency-free, tenant-scoped API contract with explicit
quota configuration so those mechanics can be tested without guessing product
defaults.

## Work breakdown

### Platform foundation (unblocked)

- [x] Add a versioned persistence schema for content identity, lineage,
  artifacts, lifecycle/preferences and evidence references.
- [x] Add DB-API adapters for durable artifacts, generic aggregate state,
  transactional outbox delivery and explicit quota reservations.
- [x] Add a provider-neutral/local object-store adapter with ingestion
  TTL/deletion-audit semantics; reference audio must not silently fall back to
  a versioned bucket.
- [x] Wire the same object-store contract to an injected S3-compatible client;
  deployment-specific credentials, lifecycle rules and recovery objectives
  remain external configuration.
- [ ] Validate the adapter against the selected managed service after
  hosting/retention/recovery requirements are approved.
- [x] Add a stage-event/outbox seam and an idempotent short-workflow starter;
  long-lived `PerformanceOrder` state remains database state.
- [x] Add a Temporal composition-root bridge that receives the stable event
  identity and payload without importing the SDK into domain packages.
- [ ] Wire the outbox bridge to a managed workflow worker after deployment and
  retry/timeout policy are approved.
- [x] Add Docker-backed smoke checks for the persistence and object-store
  contracts, without checking in credentials or generated data.
- [x] Run the Postgres adapters against a clean Docker database (artifacts,
  aggregate revision, outbox acknowledgement and quota commit).
- [x] Update CLI/API-facing status documentation with explicit readiness and
  failure states.

### Phase 3 product surface (local contract complete; production rollout requires decisions)

- [x] Implement dependency-free tenant-scoped identity and quota endpoints
  with no default limits or account creation behavior.
- [x] Cover the API contract with tests for authentication, tenant isolation,
  idempotent reservations, quota exhaustion and invalid requests.

- [ ] Choose authentication/tenant boundary and retention policy.
- [ ] Define quota units, reservation/refund semantics and billing authority.
- [ ] Select an identity provider and deploy the API/web surface only after
  those choices are recorded in an ADR and covered by acceptance tests.

### Empirical/model work (blocked by human/data inputs)

- [ ] Promote MIR/alignment/F0 bindings only from exact passed Evidence.
- [ ] Build melody, lyric and Burmese tone engines from reviewed data and
  native-speaker evaluation; no placeholder quality claims are permitted.
- [ ] Revisit broader platform extraction after a real second vertical exists.

## Non-goals

- A fake production provider or a fabricated benchmark result.
- A three-month workflow that stores business state inside the workflow engine.
- A generic multi-tenant abstraction before the product's tenant and rights
  semantics are known.

## Acceptance criteria

- [x] Existing Phase-0/1 tests remain green and dependency direction remains
  enforced.
- [x] Durable schemas preserve content immutability, one canonical hash and
  exact Evidence requirements.
- [x] Ingestion objects are isolated from versioned objects and every hard
  deletion is auditable.
- [x] Duplicate stage events are idempotent and a stage workflow never creates
  more than one output `TrackVersion` per transform operation.
- [x] Docker smoke checks pass from a clean checkout using only documented
  local configuration.
- [x] The local API contract enforces tenant ownership and never invents quota
  limits, billing or account-creation semantics.
- [x] Every blocked item names its missing decision/data rather than carrying a
  placeholder implementation into production paths.

## Blockers / required inputs

- Human-reviewed protocol JSON and real Burmese evaluation data for model
  promotion (tracked in `0001-phase0-real-evals.md`).
- Product decision for authentication, tenancy, retention and quota units.
- Operations decision for managed Postgres/object storage/Temporal hosting and
  its recovery objectives before a production deployment claim.

## Decision log

- 2026-08-27: Start a separate Phase-2/3 plan instead of marking the Phase-0
  plan complete. ADR-0005 already fixes the durable-state/short-stage split;
  this plan makes the implementation order explicit and keeps empirical and
  product blockers executable.
- 2026-08-27: Implemented the provider-neutral storage/workflow foundation,
  append-only PostgreSQL migration and local contract tests. The Docker smoke
  run validated the migration; managed hosting and recovery claims remain open.
- 2026-08-27: Added the dependency-free API/readiness shell and explicit
  in-memory quota contract. Production identity, retention, billing and
  deployment remain unchecked because they require product/operations input.
