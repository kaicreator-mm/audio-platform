# Dataset manifests

Audio does not live in git. **Dataset identity does.**

ADR-0016 freezes the target format as strict UTF-8 JSONL. The header declares
`schema="apx.dataset-manifest/v1"`, `name` and `version`; each following item carries
`item_id`, `audio_hash`, `storage_ref`, `annotation_hash`, `annotator_set`,
`split`, `created_at` and `licence`.

The canonical dataset identity includes every declared field except `created_at`.
Entries are ordered by `item_id` for writing and hashing. A storage, annotation,
annotator, split or licence change is a new reviewed manifest/version; a temporary
signed URL or secret is not a valid `storage_ref`.

ADR-0018 requires one run manifest to contain only the exact split declared by
its `EvalSpec` (currently `eval`). Mixed train/eval manifests are rejected; the
runner does not silently filter rows whose identity is still present in
`dataset_hash`.

Without this, "burmese-singing-eval-v1" is not something anyone can point at
three months from now, and the permanent regression baseline is a folder of
files nobody can reconstruct.

The implementation belongs behind `eval_harness.exchange`; callers and the CLI
must not implement their own JSON parser or hasher.
