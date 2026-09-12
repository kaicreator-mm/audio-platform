# ADR-0012: Eval gates declare coverage, not just a mean

Status: accepted

## Context

The harness could PASS a run in which 19 of 20 items were never rated:
`min_raters` counted distinct raters across the whole run rather than per item.
One of these runs is the **stop condition for the entire project**, so a false
pass there is the most expensive bug in the codebase.

It also ranked every spike by mean opinion score. An alignment benchmark ranked
that way would be won by whichever pipeline reviewers merely liked.

## Three rounds of the same bug

Each review found another false green, and each had the same shape: **the gate
checked less than the spec declared.**

1. raters counted across the whole run, so 19 of 20 items could be unrated;
2. only the primary metric was evaluated, so an alignment run with 10 ms
   boundary error, a 100% failure rate and 0% unit coverage passed — and a
   synthetic voice with every Burmese tone wrong passed on intelligibility;
3. scores were collapsed to a list per item, losing `rater_id`, so one person
   submitting three times counted as three raters.

## Decision

Patching each in turn invites a fourth. **Requirements live on the
`MetricSpec`** — coverage, unique raters per item, disagreement ceiling — and
`evaluate()` iterates the spec. Adding a metric to a spec therefore adds it to
the gate; there is nowhere left for a metric to hide.

`EvalGate` keeps only run-level conditions plus a `ranking_metric`, which orders
candidates and **never decides pass/fail**.

`EvalRun.integrity_failures()` additionally rejects observations for items
outside the manifest and duplicate `(item, rater, metric)` submissions.

`GateResult` carries every `MetricResult`, not a single value.

**`MetricSource`** separates objective from subjective. Alignment is ranked by
boundary MAE and failure rate; intelligibility by rated score plus an objective
tone-error rate. Each spec sets its own direction and threshold.

High rater disagreement is reported as a signal that the **rubric** is unclear,
not that the raters are unreliable.

## Dataset identity

Audio may live outside git; the dataset's identity may not. `DatasetManifest`
records `audio_hash`, `storage_ref`, `annotation_hash`, `annotator_set`, `split`
and `licence` per item, written as JSONL under `eval/*/manifests/`.

Without it, "burmese-singing-eval-v1" is not something anyone can point at three
months later, and the permanent regression baseline is a folder of files nobody
can reconstruct.
