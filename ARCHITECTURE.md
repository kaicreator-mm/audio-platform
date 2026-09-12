# Architecture Map — v1.6

这是当前实现的短架构地图。详细产品定义见 `docs/product/PRD-v1.6.0.md`。

```text
Goal / User Intent
        |
        v
AudioOperation + ContextSnapshot
        |
        v
Pinned Domain Harness
        |
        +--> deterministic Rule/Form runtime
        +--> AIExecutionPort (model orchestration stays in AI Runtime)
        |
        v
Typed ActionPlan
        |
        v
Audio Capability Registry
        |
        +--> FFmpeg / FFprobe
        +--> scientific audio providers
        +--> optional DSP / ML providers
        |
        v
Artifacts + Measurements
        |
        v
Validation + DecisionPacket + Evidence
        |
        +--> replay / benchmark / governed evolution
```

## Default durable runtime

```text
Ops Web
  -> FastAPI Ops API
  -> application use cases
  -> scoped repositories / UoW
  -> SQLite
       -> durable jobs table
       -> local bounded executor OR DB polling worker

Media/artifacts -> local filesystem
```

SQLite is a supported primary runtime, not a development fallback.

## Optional adapters

- PostgreSQL: higher concurrency / multi-process database backend.
- S3-compatible storage: remote object storage.
- Playwright: optional browser smoke validation only.
- Scientific/ML audio providers: lazy and capability-gated.

Redis/RQ is not part of the runtime contract.

## Package boundaries

```text
media-core
   ^
audio-kernel <----- audio-providers
   ^                    ^
   |                    |
burmese-music      audio-production <----- audio-harness
        ^                 ^
        |                 |
      apps -------- composition roots

adapters -> provider-neutral infrastructure adapters
eval-harness -> evidence/evaluation gates
```

## Stable invariants

- Platform packages do not import Burmese vertical policy.
- Canonical timeline truth uses integer samples at 48 kHz.
- Published version/evidence identity is immutable.
- Measurement does not equal aesthetic truth.
- Jobs are execution mechanics; `AudioOperation` carries product semantics.
- Database is the sole durable job authority.
- Harness snapshots are pinned before execution.
- LLMs may select only registered capabilities; they cannot invent provider calls.
- AI model routing/critic/judge/consensus belongs to AI Runtime.
- Optional provider absence must fail closed and never silently downgrade semantics.
- Cairn/dx-service may propose knowledge/rules but cannot mutate ACTIVE Harness directly.
- License-gated libraries are never silently enabled.

## Known debt

- `LibraryService` and compatibility repository are still large historical facades.
- Some professional workflows are analysis-first foundations rather than calibrated expert production recipes.
- ML provider bindings still require local model/checkpoint benchmark evidence.
- Goal-first Production Workbench UI is not yet as mature as the Ops/Engineering UI.
