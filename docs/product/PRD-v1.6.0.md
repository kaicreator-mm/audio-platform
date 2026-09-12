# Audio Platform PRD v1.6.0 — Standalone Audio Capability Baseline

Date: 2026-09-12  
Status: Implementation baseline  
Supersedes for new work: PRD v1.5 execution roadmap (v1.5 P0 contracts remain compatible)

## 1. Product definition

Audio Platform is an AI-native music and audio production platform built around an executable,
versioned and continuously evolving Music & Audio Domain Harness. The platform converts professional
practice into structured workflows, techniques, decision models, constraints, validation rules and
reviewable evidence. Generic LLMs are used only behind the AI Runtime port; deterministic audio
measurement and execution are delegated to typed Audio Capabilities backed by mature libraries.

v1.6 makes the repository a practical local-development baseline: SQLite and local files are the
complete default runtime, PostgreSQL and S3 are optional scale-out adapters, Redis/RQ is not required,
and browser automation is an optional release smoke gate rather than a runtime dependency.

## 2. Why v1.6

v1.5 P0 established Harness contracts, persistence, resolver/compiler, forms, evidence, replay and an
AI Runtime boundary. The remaining product gap is execution: the repository has interfaces for audio
measurement/separation/pitch but very few production providers. Infrastructure is also heavier than
needed for a single-user/internal production tool.

v1.6 therefore prioritizes:

1. Standalone-first runtime closure.
2. Typed Audio Operation and Audio Capability contracts.
3. Mature-library provider adapters with explicit availability/licensing metadata.
4. Professional deterministic analysis/transform primitives.
5. Harness-driven planning and reviewable DecisionPackets.
6. Benchmark/evolution/creative foundations that stay executable without forcing optional ML stacks.
7. Comprehensive local tests plus explicit local-only validation tasks for GPU/model/system services.

## 3. Non-goals

- Build a DAW from scratch.
- Reimplement mature DSP algorithms when a maintained library can be adapted.
- Put model routing, fallback, critic/judge/consensus policy inside Audio Platform.
- Make PostgreSQL, Redis, S3, CUDA, Chromium or large ML checkpoints prerequisites for normal use.
- Treat optional third-party model output as calibrated without benchmark evidence.
- Hide GPL/AGPL/non-commercial model licensing behind generic provider names.

## 4. Runtime profiles

### 4.1 Standard profile — mandatory baseline

- SQLite database.
- Local filesystem object/media store.
- DB-backed durable jobs.
- Local bounded executor or DB polling worker.
- FFmpeg/FFprobe when media codec conversion/probing is required.
- No Redis/RQ.
- No S3.
- No browser runtime requirement.

### 4.2 Optional profiles

- PostgreSQL: multi-process/high-concurrency database backend.
- S3-compatible object storage.
- Browser validation: Playwright + Chromium, release smoke only.
- Scientific audio: NumPy/SciPy/SoundFile/librosa/pyloudnorm/soxr.
- DSP effects: Pedalboard only when the operator deliberately accepts GPLv3 implications.
- ML audio: Torch/Torchaudio, separation, pitch/transcription and structure providers installed and
  validated independently.

## 5. Architecture

```text
Goal / User intent
        |
        v
AudioOperation + ContextSnapshot
        |
        v
Pinned Domain Harness
        |
        +--> deterministic Rule/Form evaluation
        |
        +--> AIExecutionPort (AI Runtime owns model orchestration)
        |
        v
Typed ActionPlan
        |
        v
AudioCapabilityRegistry
        |
        +--> measurement providers
        +--> analysis providers
        +--> transform providers
        +--> model providers
        |
        v
Artifacts + Measurements
        |
        v
Validation + DecisionPacket + OperationEvidence
        |
        +--> replay / benchmark / rule review / evolution
```

The Harness never calls a third-party library directly. It selects typed capabilities; providers
implement those capabilities and are replaceable.

## 6. Core contracts

### 6.1 AudioOperation

An AudioOperation is the product-level unit of work. Jobs are execution mechanics and MUST NOT replace
AudioOperation semantics.

Required fields:
- operation_id
- goal
- operation_kind
- input_artifacts
- context snapshot
- pinned harness snapshot id
- requested capabilities
- state
- created/updated timestamps

### 6.2 ContextSnapshot

A deterministic, canonical JSON snapshot of facts available to planning: source properties,
measurements, target/delivery profile, human selections and evidence references. Mutable runtime
objects are never embedded.

### 6.3 AudioCapability

Typed capability metadata:
- capability_id
- category: probe / decode / measure / analyze / transform / model
- input/output media types
- parameter schema
- deterministic flag
- destructive flag
- preview support
- availability state
- provider identity/version
- license class
- validation requirements

### 6.4 ActionPlan / ActionStep

A plan contains only registered capability ids and canonical JSON parameters. Unknown capability ids
fail closed. A planner may be deterministic or may use AI Runtime, but it may not invent provider APIs.

### 6.5 DecisionPacket

Persistable professional decision summary, not chain-of-thought:
- observations
- rules/techniques considered
- selected action ids
- rejected alternatives (short structured reasons)
- expected effect
- risks
- confidence label where calibrated
- human decision
- validation plan
- AI Runtime operation id when used
- harness snapshot id

### 6.6 BenchmarkCase / BenchmarkResult

Fixed corpus contract supports visible development cases and hidden validation cases. Required metrics
include task success, invalid action rate, unnecessary action rate, evidence completeness,
reproducibility, human intervention, latency and AI cost where applicable.

## 7. Provider strategy

### Tier A — baseline providers

- FFmpeg/FFprobe: probe, decode/encode, format conversion, canonicalization.
- Local WAV fallback: deterministic fixtures/tests where FFmpeg is unnecessary.

### Tier B — recommended scientific audio extras

Adapters are lazy-imported and never required to import the core platform:
- SoundFile: PCM/WAV/FLAC read/write.
- NumPy/SciPy: signal arrays and deterministic primitives.
- pyloudnorm: ITU-R BS.1770 integrated loudness + EBU LRA.
- librosa: spectral/rhythm/onset/features.
- soxr: high-quality resampling.
- noisereduce: optional spectral-gating repair operator.

### Tier C — optional/model-heavy providers

- Torch/Torchaudio primitives.
- Demucs-compatible separator: compatibility only; provider must expose upstream maintenance state.
- Basic Pitch: transcription/pitch candidate, local validation required.
- torchcrepe/other F0 provider: benchmark required before production binding.
- all-in-one / compatible modern fork: music structure candidate, benchmark required.

### Tier D — license-gated providers

- Pedalboard: GPLv3. Adapter may exist but is never a default dependency or silently enabled.
- Essentia: AGPLv3/commercial licensing considerations. Adapter/contract may exist; distribution and
  production enablement require explicit project licensing decision.
- madmom pretrained model/data: non-commercial model/data constraints; never a default production
  binding without explicit review.

## 8. P0–P3 delivery scope

### P0 — Standalone & Audio Capability Foundation

- Make SQLite/local files the documented and tested standard runtime.
- Remove Redis/RQ from required runtime and dependency graph.
- Keep PostgreSQL/S3 optional.
- Add DB-backed local executor/recovery path.
- Add audio-providers workspace package and provider/capability registry.
- Add FFmpeg, SoundFile, pyloudnorm, librosa, soxr and noisereduce adapters where available.
- Add provider discovery/report CLI/API-neutral function.
- Add provider license/availability metadata and fail-closed optional imports.

Exit gate: core imports without optional scientific/ML libraries; SQLite flow and provider registry tests
green; no Redis/RQ import in production runtime.

### P1 — Professional Execution Core

- AudioOperation, ContextSnapshot, ActionPlan, ActionStep, DecisionPacket contracts.
- Capability-driven deterministic executor.
- AI Runtime planner adapter seam using existing AIExecutionPort only.
- Professional seed workflows: Source Inspection, Delivery QC, Mix Diagnosis, Mastering, Audio Repair.
- Deterministic analysis/transform capability coverage sufficient for those workflows.
- A/B artifact comparison contract and goal-first workbench backend read model.

Exit gate: typed end-to-end operations can execute locally and emit evidence without free-form tool
calls; deterministic workflows replay byte-stably at the decision/evidence level.

### P2 — Benchmark & Governed Evolution

- Benchmark corpus/schema and evaluation runner.
- Rule lifecycle/promotion guard extensions.
- Impact replay and shadow evaluation services.
- KnowledgeBinding/Cairn port and HarnessProposal/dx-service port contracts.
- No network contract is guessed: only ports + deterministic fakes are shipped unless a real service
  contract is present.
- Evolution provenance/audit chain.

Exit gate: provider/harness candidates cannot become production bindings without exact benchmark or
review evidence; proposal/replay/shadow flow works with deterministic fakes.

### P3 — Creative Harness Foundation

- Creative semantics contracts for arrangement, composition and sound design.
- Structured creative alternatives rather than one-shot text.
- Anti-homogenization constraints: controlled exception/novelty metadata and regression corpus.
- Creative outputs remain plans/decisions unless a registered capability can execute them.

Exit gate: creative plans are canonical, reviewable and replayable; no unsupported audio-generation
claim is made.

## 9. User experience

Primary workbench is goal-first:

1. Choose goal.
2. Platform inspects source and precomputes deterministic context.
3. Harness generates a structured form/options.
4. Planner creates a typed plan.
5. User previews or approves high-risk steps.
6. Executor runs registered capabilities.
7. Platform compares before/after measurements and artifacts.
8. DecisionPacket and evidence are saved.

Administrative Harness/Jobs/Evidence screens remain secondary engineering views.

## 10. Testing strategy

Mandatory in-repo:
- contract/unit tests
- provider import-isolation tests
- deterministic generated WAV fixtures
- scientific provider integration tests when installed
- SQLite repository/concurrency/recovery tests
- planner/executor fail-closed tests
- operation/evidence replay tests
- benchmark runner tests
- frontend Vitest/build where toolchain is present

Optional local gates:
- PostgreSQL-specific locking/constraint/index/migration tests
- Playwright browser smoke
- CUDA/GPU model provider tests
- model weight download/cache tests
- S3-compatible storage integration
- real Cairn/dx-service/AI Runtime integration once contract/config is supplied

## 11. Release acceptance

A v1.6 local-development baseline is acceptable when:
- a fresh checkout can run core tests and SQLite workflows without Redis/RQ/PostgreSQL/S3;
- all optional providers report availability without crashing core import;
- at least FFmpeg + installed scientific provider integrations have real tests;
- every model-heavy or license-gated provider not verified in the build environment has an explicit
  local-validation task with install, fixture, expected output and pass/fail evidence requirements;
- docs and dependency declarations match code.
