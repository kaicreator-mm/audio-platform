# Local Task DAG

```text
LOCAL-00 Workspace identity
  └─ LOCAL-01 Locked env + static gates
      ├─ LOCAL-02 Frontend toolchain
      ├─ LOCAL-03 SQLite release profile
      ├─ LOCAL-04 PostgreSQL optional backend
      ├─ LOCAL-05 S3 optional backend
      └─ LOCAL-06 Playwright optional smoke

LOCAL-07 Scientific audio clean-room
  ├─ LOCAL-08 Pedalboard license decision
  ├─ LOCAL-09 Demucs separation benchmark
  ├─ LOCAL-10 Singing F0 benchmark
  ├─ LOCAL-11 Structure-analysis benchmark
  ├─ LOCAL-12 Essentia license decision
  └─ LOCAL-13 GPU/Torch matrix

LOCAL-14 AI Runtime live integration smoke
LOCAL-15 Professional audio calibration/evidence
  └─ LOCAL-16 Final local closeout
```

LOCAL-16 depends on every task that is applicable to your intended deployment profile.
Tasks that are intentionally not adopted (for example Pedalboard/Essentia after a license decision)
must be closed as `NOT_ADOPTED`, not left ambiguous.
