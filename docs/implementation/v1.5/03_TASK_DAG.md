# Task DAG / Parallel Waves

## Wave 0
`P0-00 → P0-01`

## Wave 1 — Contracts
`P0-00 → P0-02`

P0-02 完成并 Freeze 后进入 runtime。

## Wave 2 — Runtime Core（可并行）
- `P0-02 → P0-03`
- `P0-02 → P0-04`
- `P0-02 → P0-06`
- `P0-02 → P0-07`
- `P0-02 → P0-08`

`P0-03 + P0-04 → P0-05`

## Wave 3 — API/UI/Seed
- `P0-05 → P0-09`
- `P0-07 → P0-10`
- `P0-09 → P0-11`
- `P0-05 + P0-06 → P0-12`
- `P0-05 + P0-06 → P0-13`
- `P0-05 + P0-06 → P0-14`

## P0 Gate
`P0-08..P0-14 → P0-15`

---

## P1
- `P0-15 → P1-01`
- `P1-01 → P1-02`
- `P1-02 → P1-03`

P1-03 后以下可并行：
- P1-04 Vocal
- P1-05 Mix Diagnosis
- P1-06 Mixing
- P1-07 Mastering
- P1-08 Audio Repair
- P1-09 Production UI
- P1-10 Compatibility Cleanup

`P1-04..P1-09 → P1-11 Benchmark`

---

## P2
`P1-11 → P2-01 / P2-05 / P2-06`

- `P2-01 → P2-02`
- `P2-02 → P2-03`
- `P2-02 + P2-03 → P2-04`
- `P2-05 + P2-06 → P2-07`
- `P2-02 + P2-07 → P2-08`
- `P2-04 + P2-08 → P2-09`
- `P2-09 → P2-10`
- `P2-10 → P2-11`

---

## P3 Hard Gate
`P2-11 → P3-00`

只有 P3-00 通过后：
- P3-01
- P3-02
- P3-03
- P3-04
- P3-05
- P3-06
- P3-07

## Parallel Work Rule

- 每个 Task 一个 branch/worktree。
- 同 Wave 且无 dependency 的 Task 可以低成本模型并行。
- Contract 先合并，implementation 再开始。
- 禁止两个 Task 同时大范围重构 `LibraryService` / compatibility repository。
