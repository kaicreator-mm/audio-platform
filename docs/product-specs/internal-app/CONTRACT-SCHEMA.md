# Internal app decision and evidence contract schema

Status: active

This file defines only how an internal-app gate becomes machine-checkable. It does not supply, approve, or recommend any decision or evidence value.

## Registry schema

`docs/exec-plans/active/0003-internal-app-gates.toml` has schema `audio-platform.internal-app-gates/v1` and one `[[gates]]` table per unique gate.

Every gate has exactly these fields:

| Field | Type | Rule |
| --- | --- | --- |
| `id` | string | Unique `HCD-*` or `HUMAN-*` ID |
| `status` | string | Exactly `pending`, `accepted`, or `blocked` |
| `contract_complete` | boolean | Must be `true` only for `accepted` |
| `owner` | non-empty string | Accountable role; not proof of acceptance |
| `evidence` | repository-relative path | Must be a regular file for `accepted` |
| `artifact_schema` | string | Must match the artifact's declared schema |
| `accepted_by` | string | Empty unless accepted; non-empty when accepted |
| `accepted_at` | string | Empty unless accepted; RFC 3339 timestamp with UTC offset when accepted |
| `decision_ref` | repository-relative path | Empty unless accepted; existing ADR/approval record when accepted |
| `evidence_sha256` | string | Empty unless accepted; lowercase 64-character SHA-256 of exact evidence bytes when accepted |
| `required_inputs` | string array | Every path must exist; files or directories are allowed. If a path is a task result or an exact write produced by a task, that task result must be complete with targeted/full-check exit 0 |

A blocked gate keeps acceptance fields empty. Its blocker is recorded in the evidence/decision workflow, not invented in this registry.

`required_inputs` records decision context, not an immutable snapshot of every mutable target file. Non-task inputs are existence-checked only. A decision that governs a later-generated configuration must put the exact expected output in its hash-protected evidence contract, and a downstream conformance task must compare the generated file with that contract.

For this upgrade, infrastructure is already running outside the repository. The
authoritative Compose definition is `D:/Data/Docker/citylink/v2/docker-compose.yml`
with its sibling `D:/Data/Docker/citylink/v2/.env`, and the Compose project is `v2`.
The repository's `infra/compose.yaml` is not an upgrade input, execution source, or
write target. Because registry paths are repository-relative and the checker rejects
absolute paths, the external Compose path is intentionally not placed in
`required_inputs`; HCD-08 evidence must instead record the approved external project,
non-secret configuration fingerprint, service/resource allowlist, and read-only
health commands. LUN-INF-01/02/03/08/10/11 may observe that project only and must not
start, stop, recreate, remove, or mutate it.

## Decision Markdown schema

Artifacts with schema `audio-platform.internal-app-decision/v1` are UTF-8 Markdown and begin with these exact non-empty metadata lines:

```text
Schema: audio-platform.internal-app-decision/v1
Gate: HCD-XX
Status: accepted
Accepted by: <accountable identity>
Accepted at: <RFC 3339 timestamp with offset>
Decision reference: <repository-relative ADR path>
```

They contain every heading below with non-empty content:

```text
## Exact values
## Interfaces and states
## Errors and failure policy
## Persistence and transaction owner
## Exact files and commands
## Acceptance fixtures
## Compatibility and migration
## Excluded choices
```

The registry metadata must match the artifact metadata byte-for-byte where fields overlap.

Before co-acceptance, a complete Sol technical draft uses this non-accepted
header so draft authorship cannot be mistaken for approval:

```text
Schema: audio-platform.internal-app-decision/v1
Gate: HCD-XX
Status: pending
Drafted by: Sol (technical owner)
Acceptance required from: named accountable co-owner
Decision reference: repository-relative proposed ADR path
```

The checker does not treat this draft header as usable evidence. Acceptance
requires replacing it with the exact accepted header above, recording the
co-owner identity and timestamp in the registry, and hashing the accepted bytes.

## Human-gate Markdown schema

Artifacts with schema `audio-platform.human-evidence-gate/v1` begin with:

```text
Schema: audio-platform.human-evidence-gate/v1
Gate: HUMAN-...
Status: accepted
Accepted by: <accountable identity>
Accepted at: <RFC 3339 timestamp with offset>
Decision reference: <repository-relative approval record>
```

They contain non-empty `## Evidence inputs`, `## Observed results`, `## Binding`, `## Rights or authority`, and `## Unresolved limitations` sections. Real values and source paths are required; a software test cannot accept this gate.

## SeaweedFS capability JSON schema

`audio-platform.seaweedfs-capabilities/v1` is a JSON object with:

- `schema`, `gate`, `observed_at`, `observed_by`, `endpoint_fingerprint`, `server_version`, and `configuration_fingerprint` strings;
- `capabilities`, an object with exactly `metadata`, `copy`, `range`, `presign_get`, `presign_put`, `multipart`, and `multipart_abort` entries;
- each capability entry has `status` equal to `passed`, `failed`, or `unknown`, plus non-empty `command`, integer `exit_code`, and `evidence` fields;
- `cleanup`, with the exact isolated test bucket/key and observed cleanup result;
- no secret, credential, bearer token, access key, or raw audio field.

Capability observation artifacts retain `passed|failed|unknown` for every entry,
including failed probe runs. The registry may mark `HUMAN-SW-01` accepted only
when all seven entries are `passed`; otherwise it stays pending or blocked. This
single-gate rule prevents a failed/unknown capability from unlocking a task that
depends on the overall gate.

## PRE evidence JSON schemas

All PRE JSON artifacts contain `schema`, `observed_at`, and `sources`, where every source entry has a repository-relative `path` and lowercase SHA-256.

- `baseline.json` schema `audio-platform.current-baseline/v1`: `commands` entries contain command, integer exit code, and redacted output summary; `tools` contains exact versions; `worktree` contains porcelain status lines; `write_targets` contains every exact-write path parsed from plan task rows and records either `{state: "absent"}` or `{state: "present", sha256: <lowercase hash>, porcelain_status: <exact status or empty>}`.
- `current-api.json` schema `audio-platform.current-api/v1`: `routes` entries contain path, method, auth input, request/result shape, source symbol, and covering tests; `identity`, `tenant_quota`, `callers`, and `unknowns` are explicit arrays/objects.
- `current-persistence.json` schema `audio-platform.current-persistence/v1`: `tables`, `constraints`, `adapters`, `transactions`, `callers`, `covering_tests`, and `unknowns` are explicit; its validator compares the table and public-adapter sets with current source.
- `current-execution-storage.json` schema `audio-platform.current-execution-storage/v1`: `object_methods`, `bucket_policies`, `workflow_starters`, `outbox`, `temporal_bridge`, `callers`, `covering_tests`, and `unknowns` are explicit; its validator compares public symbol sets with current source.

Unknown values must be represented in `unknowns`, never omitted or guessed.

## Placeholder rejection

The gate checker rejects accepted evidence containing a case-insensitive standalone `TBD` or `TODO`, angle-bracket placeholders such as `<value>`, an empty required metadata value, or an empty required section. It does not reject ordinary prose containing the word “unknown” because unknown can be a real observed result.

## Checker CLI

```text
uv run python scripts/check_internal_app_gates.py \
  --registry docs/exec-plans/active/0003-internal-app-gates.toml \
  --require HCD-01 \
  --require HCD-02
```

`--registry` is required once and `--require` is required one or more times. Duplicate requested IDs are accepted once. Unknown IDs are schema errors.

Exit codes:

- `0`: all requested gates are accepted and valid;
- `2`: invalid arguments, TOML, registry schema, duplicate/unknown ID, or artifact-schema mismatch;
- `3`: at least one requested gate is pending;
- `4`: at least one requested gate is blocked;
- `5`: required input/evidence/reference missing, incomplete contract, metadata mismatch, invalid timestamp/hash, stale hash, or banned placeholder.

When several errors exist, precedence is `2`, `4`, `3`, then `5`. Output contains only gate IDs and stable failure classes; it never prints evidence bodies or secrets.
