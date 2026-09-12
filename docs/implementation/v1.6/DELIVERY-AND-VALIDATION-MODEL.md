# v1.6 Delivery and Validation Model

The v1.6 repository now contains the Local Completion Task Pack as part of the versioned project
baseline. The Hidden Validation Pack intentionally remains external.

## Repository-owned

- `docs/implementation/v1.6/local-validation/`
  - LOCAL-00 through LOCAL-16
  - Task DAG
  - machine-readable task registry
  - evidence schema
- `scripts/validation/`
  - local validation runner
  - optional-provider probe
  - closeout checker
- `docs/development/prompts/V1.6-LOCAL-COMPLETION-AND-HIDDEN-VALIDATION-MASTER-PROMPT.md`

## External-only

`audio-platform-v1.6.0-hidden-validation-pack.tar.xz`

The hidden pack must remain outside the repository until LOCAL-16 is complete and the implementation
is frozen. Do not copy hidden tests, fixtures, manifests, thresholds, or expected outcomes into the
repository.

## Evidence

Raw local validation evidence belongs under `runtime/v1.6-local-evidence/` and must not be committed.
Only summarized status/support/validation documents belong in Git.
