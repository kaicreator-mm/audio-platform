# Harness replay reports

Deterministic baseline-vs-candidate replay reports written by the durable
`harness.replay` worker job (v1.5 P0-14). Reports are byte-reproducible:
file name is the replay id; a retry of the same job overwrites the same file
with identical bytes. Seeded baselines live in `eval/harness/baselines/`.
