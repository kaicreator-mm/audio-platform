# ADR-0003: What "immutable" means for a version

Status: accepted

## Context

v0.5 declared "Version and Operation are immutable" and then hung
`production_status`, `is_finalized` and `user_starred` on `TrackVersion` — all
of which obviously change. `user_starred` is mutable by definition: a user stars
today and unstars tomorrow.

## Decision

**Content is immutable**: the assets a version points at, and its lineage.
**Lifecycle and user preference are mutable**, and live in separate records:
`VersionLifecycle`, `UserVersionPreference`.

Two fields are removed outright:

* **`production_status`** — analysis is an `Activity` producing no version, and
  a version can be structure-analysed but not f0-analysed. A single `analyzed`
  state compresses orthogonal facts back into one machine, which is the exact
  mistake fixed one revision earlier. Completeness is expressed by artifact
  presence: `store.has(version, ArtifactType.F0)`.
* **`fingerprint_id`** — a version accumulates fingerprints as the schema
  evolves (1.0, 1.1, 2.0), and once reference audio is deleted the old ones must
  be kept. A single pointer cannot express this; query the artifact store.

`LifecycleState` is deliberately `draft | final` only.

## Enforcement

`tests/test_versions.py::test_version_has_no_status_or_fingerprint_fields`
asserts the banned field names — including `parent_version_id`, see ADR-0001 on
the DAG.
