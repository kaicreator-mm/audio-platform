# ADR-0030: Internal application object-storage protocol

Status: accepted — 2026-08-27 by repository owner (architecture authority)

## Context

The current object-store abstraction provides put/get/delete, while the internal app
needs metadata, range reads, copy, presigned transfer, multipart handling, and safe
orphan cleanup. SeaweedFS support must be observed rather than inferred.

## Proposed decision

- Extend provider-neutral ports one capability at a time with typed metadata and
  closed error semantics.
- Keep immutable content-addressed object keys. No overwrite operation is exposed.
- Permit presigned transfer or multipart behavior only when `HUMAN-SW-01` records all
  seven required capabilities as passed; any failed or unknown entry keeps the overall
  gate unusable and the behavior hidden.
- Define an orphan as a completed object older than 24 hours with no PostgreSQL asset,
  version, artifact, upload-session, or in-flight job reference.
- Require inventory, dry run, an exact approval ID containing the object set hash, and
  append-only deletion audit before cleanup.

## Consequences

Unsupported S3 behavior fails closed, and cleanup cannot race active uploads. The
protocol is accepted independently of live capability claims; `HUMAN-SW-01` remains
required before measured provider behavior is exposed.

## Evidence

The full Sol technical proposal is
`docs/product-specs/internal-app/object-storage-contract.md`.
