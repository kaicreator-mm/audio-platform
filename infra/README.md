# Infrastructure reference

Current internal runtime uses operator-managed external PostgreSQL/Redis/SeaweedFS and repository-owned application
processes. `infra/compose.yaml` remains a legacy/local scaffold, not the v1.5 deployment authority.

v1.5 reuses:

- PostgreSQL durable truth
- Redis/RQ execution projection
- S3-compatible object storage

It does not add Neo4j, Kafka, LangGraph, OPA sidecar or a new Temporal runtime in P0–P2.

See `../docs/operations/CONFIGURATION.md`, `../docs/operations/STORAGE-AND-JOBS.md`,
and the existing runbooks under `../docs/runbooks/`.
