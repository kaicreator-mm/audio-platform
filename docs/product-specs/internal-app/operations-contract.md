Schema: audio-platform.internal-app-decision/v1
Gate: HCD-08
Status: accepted
Accepted by: Repository owner (architecture authority)
Accepted at: 2026-08-27T20:21:15+06:30
Decision reference: adr/0032-internal-app-operations.md

# Internal application operations contract

## Exact values

The authoritative runtime is the already-running external Compose project `v2`
at `D:/Data/Docker/citylink/v2/docker-compose.yml` with sibling `.env`. The
observed compose-file SHA-256 on 2026-08-27 is
`594ab430bc79a9578c1fb7506ef0d1fd6e6bd560001695d0244513067557aa42`.
The `.env` bytes, values, and hash are intentionally not recorded.

The exact read-only service/container/image allowlist observed on 2026-08-27 is:

| Service | Container | Image reference | Observed image digest | Compose config hash | Published TCP ports |
| --- | --- | --- | --- | --- | --- |
| `postgres` | `my_pg_all` | `pg18-global:latest` | `sha256:73b16f092205e4e0f3531a82de0c82ce65f00e757bffb8caec36cd97e0e0a8d3` | `3957238db5ff612f9b3c2d57376c8c4272824c02de6e4c3570283724bb757841` | `5432` |
| `redis` | `my_redis_v2` | `redis:latest` | `sha256:63e868dc880e93d92619b88395d578ea5ab37f15f873ecf4dc58aac7666582c8` | `d7d60822879ff04958e856e351c091ea04b73366adba3105e78426369b595109` | `6379` |
| `seaweedfs` | `my_seaweedfs` | `chrislusf/seaweedfs:latest` | `sha256:ffe7f982d7ef98c5aeb36de4325242c523b6297b44befdb3677d71b20688a872` | `5339c057cd4334ee07a4aabba7ebb7e2110888cea7099768f47dc25d904edb03` | `8080, 8333, 8888, 9333` |

Read-only binary probes observed PostgreSQL `18.1`, Redis `8.4.0`, and
SeaweedFS `4.07` on the same date. These observations identify the candidate
runtime but do not prove application compatibility or S3 capabilities.

All three containers must have Compose project label `v2` and network
`v2_app_network`. Mutable `latest` tags are not acceptance evidence; the
digests and per-service Compose config hashes above are the non-secret resolved
configuration fingerprint. Any compose-file hash, project, service/container
name, config hash, network, port, or digest change makes this proposal stale and
requires HCD-08 reinspection and infrastructure-owner acceptance.

Repository-owned local processes are ops API, RQ worker, Vite server, and
Playwright. External PostgreSQL/Redis/SeaweedFS processes, containers, images,
networks, volumes, databases, buckets, and credentials are never lifecycle
targets. The actual application database/role and credential URLs must be
provided explicitly; compose environment defaults are not assumed to exist in a
persistent PostgreSQL cluster.

## Interfaces and states

External health states are `reachable`, `unreachable`, `unauthorized`, and
`unknown`; only an authenticated service-specific probe can report `reachable`.
Application readiness is `ready` only when the configured PostgreSQL database,
authenticated Redis, and required object-store capabilities pass. Liveness is
independent from readiness.

Each E2E run uses a random lowercase `run_id` and only:

- PostgreSQL schema `audio_platform_test_{run_id}` inside the explicitly
  authorized test database;
- Redis keys `audio-platform:test:{run_id}:*` in the configured test database;
- object keys `tests/{run_id}/*` in the explicitly authorized test bucket.

Fixture setup creates only that namespace after verifying project/service and
configured target. Cleanup enumerates and verifies the same exact namespace.
Failure residue is reported, not broadened into a prefix/global delete.

Logs are newline JSON with `timestamp`, `level`, `service`, `environment`,
`request_id`, `correlation_id`, `operator_id`, `job_id`, `operation_id`,
`event`, and safe `details`. Metrics are request count/latency/errors, queue
depth/age, job transitions/duration/failures, reconciliation count, database
pool use, object-operation latency/errors, and cleanup candidates/executions.
Metric labels never contain raw IDs, filenames, hashes, URLs, or credentials.

Pilot artifacts are bound to the exact manifest SHA-256. Relative output prefix
is `pilots/{manifest_sha256}/{run_id}/`; report, evidence, audit, and generated
artifacts are separate immutable objects. No pilot execution occurs without
`HUMAN-PILOT-01` binding the corpus authority, operator, time window, bucket,
prefix, revocation contact, and allowed actions.

## Errors and failure policy

An unrecognized project/service/container/digest/config hash, missing explicit
test target, unauthorized probe, pre-existing fixture namespace, or cleanup set
mismatch stops before mutation. Commands never fall back to repository
`infra/compose.yaml` or a default Docker project.

Local API/worker restart is permitted. External container restart, Compose
`up/down/start/stop/restart/pull/build`, image removal, volume/network removal,
database drop, bucket deletion, credential rotation, and global Redis flush are
forbidden by this contract.

Startup failure exits non-zero after one bounded probe sequence. Rollback stops
new local work, restores the previous repository-owned application revision,
and preserves forward-compatible database/object data. Destructive schema or
object rollback is not automated.

## Persistence and transaction owner

PostgreSQL owns durable job/domain/audit state; object storage owns immutable
bytes; Redis is reconstructible. Backup scope is the explicitly authorized
application database plus asset/artifact object prefixes and their hashes.
Synthetic drill objective is zero lost fixture records/objects and completion
within 15 minutes on the local test environment. Production RPO/RTO, retention,
remote backup destination, external encryption-key ownership, and production
restore authority are outside this intranet-local authorization. They remain
unclaimed rather than blocking local development and require HCD-08
reacceptance before any production commitment.

## Exact files and commands

Only these read-only external inspection commands are approved by HCD-08:

```text
Get-FileHash -Algorithm SHA256 -LiteralPath D:/Data/Docker/citylink/v2/docker-compose.yml
docker compose -f D:/Data/Docker/citylink/v2/docker-compose.yml -p v2 config --services
docker compose -f D:/Data/Docker/citylink/v2/docker-compose.yml -p v2 ps --format json
docker inspect --format '{{.Name}}|{{.Config.Image}}|{{.Image}}' my_pg_all my_redis_v2 my_seaweedfs
docker exec my_pg_all postgres --version
docker exec my_redis_v2 redis-server --version
docker exec my_seaweedfs weed version
```

Credential-aware probes obtain redacted URLs from the external owner's approved
secret source and print only status/version/config fingerprints. Implementation
files and targeted commands are exactly INF/OPS/PILOT rows in plan 0003; none
may write the external compose or `.env` file.

## Acceptance fixtures

- Allowlist tests reject another Compose project, service, container, digest,
  database/schema, Redis prefix, bucket/key prefix, or missing run ID before any
  write.
- Health tests distinguish unreachable, unauthorized, and ready without logging
  credentials.
- Backend slice runs twice in one isolated namespace and proves idempotency.
- Local API/worker restart and simulated Redis execution loss preserve
  PostgreSQL truth without managing external services.
- Backup/restore drill uses synthetic data, verifies every row/object hash, and
  leaves the source intact.
- Rollback rehearsal proves forward-compatible data and no destructive command.
- Pilot fixture rejects an absent, changed, expired, revoked, or wrong-owner
  authorization and writes only to its bound prefix.

## Compatibility and migration

Repository `infra/compose.yaml` is legacy evidence only and is not an upgrade
input, output, or runtime source. Existing external services remain shared and
unmanaged. Local processes may be rolled forward/back independently. Database
migrations are forward-only operationally; rollback uses the previous code
against explicitly compatible schema, then a reviewed corrective migration.

## Excluded choices

- Repository/external Compose lifecycle, reading or hashing secret values,
  inferring database/role from Compose defaults, floating tags as capability
  evidence, shared unscoped fixtures, global cleanup, destructive downgrade,
  fabricated production recovery objectives, and pilot execution without human
  authority.

The repository owner accepts the recorded external-runtime allowlist, read-only
inspection, isolated fixtures, local observability, synthetic backup drill, and
local-process rollback policy. Any external service lifecycle ownership,
production recovery commitment, or changed Compose fingerprint requires HCD-08
reinspection and reacceptance.
