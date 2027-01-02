# @mixstudio/providers — MSR3-B07 provider ports

Real structured LLM planning, shot image generation and TTS adapters behind bound capabilities, with strict
plan validation, timeout/cancellation, receipts, usage and explicit unknown cost, stale output archiving with
retained artifacts, no blind resend of uncertain requests, media decode validation, host-only secrets and
fixture isolation.

Source: `src/index.ts` (single entry, exported through `package.json`). Tests and offline fixtures live in
`mixstudio/tests/B07/`.

## Capabilities and tool registry

`createToolRegistry()` registers three provider tools and rejects fixture tools unless a registry is created
with `{ allowFixtures: true }`:

| capability | tool id | outputs | verification |
|---|---|---|---|
| `llm.plan` | `provider.llm.structured@1.0.0` | `application/json` | proposal schema v1, strict plan rules, `@mixstudio/ports` `validatePlan` |
| `image.shot` | `provider.image.shot@1.0.0` | `image/png` | strict base64, full PNG decode (CRC, inflate, filters, dimensions), dimension match, request limits aligned with decoder |
| `audio.tts` | `provider.audio.tts@1.0.0` | `audio/wav` | full RIFF/WAV PCM decode, 48 kHz non-silent output, mirrors repo `CanonicalSpec` target only |

Each descriptor records schema version, supported inputs/outputs, determinism, effect, cost model, timeout,
AbortSignal cancellation, verification steps and the external data scope. `runtime.bindCapability()` requires
a registered capability plus `project:<id>` and `task:<id>` scope tokens and returns a binding carrying
tool id/version; every request re-checks the binding against project/task, capability and fixture/live mode.

## Structured proposal and plan validation

`validatePlanProposal(raw, context)` accepts an object or raw JSON text (strict parser: rejects duplicate keys,
float tokens in integer fields, unsafe numbers, over-limit input) and returns a validated `PlanProposal` plus a
schema-v1 `Plan` from `@mixstudio/ports`. It fails closed on:

- missing/wrong `schemaVersion`, unknown or missing fields at every level;
- duplicate task/placement IDs, task/clip ID collisions, duplicate edges;
- cycles and self dependencies, dangling dependencies or link endpoints, self links, missing targets;
- unknown capabilities, effect/capability mismatches, and visual capabilities (`image.shot`, `text.overlay`,
  registry image tools, context `visualCapabilities`) in audio-only projects;
- provider tasks without source inputs, references not present in `project.sourceRefs`/`knownRefs`;
- spans out of `[0, durationTicks)`, invalid span order, negative `sourceIn`, off-frame boundaries and visual
  roles in audio-only mode; span bounds apply to `dependsOn` edges as well as link edges;
- locked targets, every `locked: true` placement (even when no task references it) and locked redefinitions
  without matching `unlockAuthorization`;
- exceeding `maxTasks`, `maxClips` or known `maxCostMinorUnits`; unknown capability costs stay explicit as
  `{ kind: 'unknown' }` instead of being treated as zero.

Plan requests reject `requirement` over `MAX_PLAN_REQUIREMENT_LENGTH` (4000) and `brief` over
`MAX_PLAN_BRIEF_LENGTH` (2000) explicitly instead of truncating; full text is hashed into the minimized
projection digest. `lockedTargets` and `unlockAuthorization` are sorted before hashing. The LLM request carries
only a minimized whitelist projection (project id/mode/spec, full brief and requirement, planRev, refs,
capability list, budget, normalized locks, plan digest). Invalid model output gets at most one correction
request with the validation errors; if it is still invalid the outcome is `FAILED INVALID_PROPOSAL` with
`manualReviewRequired: true` (never success). Only envelope-level bad responses (duplicate JSON keys,
missing/invalid/non-`stop` finish_reason, missing/invalid usage, non-JSON body, invalid UTF-8) return
`INVALID_RESPONSE` without a correction request.

## Host configuration and browser boundary

Secrets and endpoints are read only in the Node Host environment with explicit `MIXSTUDIO_*` variables; no
ambient vendor keys (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `MINIMAX_API_KEY`, ...) are consulted. Reading
configuration in a browser-like environment fails with `BROWSER_SECRET_FORBIDDEN` (`window`/`document`
present or `{ runtime: { isBrowser: true } }`). `redactHostProviderConfig()` never returns API keys.

Live mode requires `MIXSTUDIO_PROVIDER_MODE=live`, `MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED=1`, https base URLs
without query strings or fragments (http only for explicit loopback with
`MIXSTUDIO_PROVIDER_ALLOW_HTTP_LOOPBACK=1`) and per-capability config:

- `MIXSTUDIO_LLM_BASE_URL`, `MIXSTUDIO_LLM_API_KEY`, `MIXSTUDIO_LLM_MODEL`;
  optional `MIXSTUDIO_LLM_MAX_OUTPUT_TOKENS`, `MIXSTUDIO_LLM_TIMEOUT_MS`;
  optional pricing `MIXSTUDIO_LLM_PRICE_{INPUT,OUTPUT}_MINOR_PER_MILLION`, `MIXSTUDIO_LLM_PRICE_CURRENCY`.
- `MIXSTUDIO_IMAGE_BASE_URL`, `MIXSTUDIO_IMAGE_API_KEY`, `MIXSTUDIO_IMAGE_MODEL`;
  optional `MIXSTUDIO_IMAGE_TIMEOUT_MS`, `MIXSTUDIO_IMAGE_PRICE_PER_IMAGE_MINOR`, `MIXSTUDIO_IMAGE_PRICE_CURRENCY`.
- `MIXSTUDIO_TTS_BASE_URL`, `MIXSTUDIO_TTS_API_KEY`, `MIXSTUDIO_TTS_MODEL`, `MIXSTUDIO_TTS_VOICE`;
  optional `MIXSTUDIO_TTS_TIMEOUT_MS`, `MIXSTUDIO_TTS_PRICE_PER_1000_CHARS_MINOR`, `MIXSTUDIO_TTS_PRICE_CURRENCY`.

Fixture pricing passes the same validation as live pricing; negative, non-integer, non-finite, malformed or
unknown pricing fields fail with `CONFIG_INVALID` and are never converted into a known zero cost.

`evaluateLiveGate(env)` returns `READY` only when live mode is explicitly authorized and all three endpoints
are configured. Otherwise it returns `NOT_RUN` (mode/authorization/endpoints absent) or `BLOCKED` (invalid
configuration), and no live verification is claimed. Tests never perform paid or cross-domain calls without
that explicit configuration; the current B07 run is `B07_LIVE=NOT_RUN`.

## Reliability semantics

- **Request identity and receipts**: each external request carries `x-mixstudio-request-id`, `idempotency-key`
  and `x-mixstudio-capability`; receipts record our request id, provider request id, HTTP status, model,
  send/receive timestamps and latency. `effectKey = sha256(project, task, capability, inputDigest,
  toolVersion, model, endpoint, attemptIntent)`; the endpoint identity is the normalized live base URL or the
  explicit fixture label.
- **Timeout / AbortSignal**: a pre-send abort returns `CANCELLED` with `uncertain: false` and sends nothing
  (including a cancellation between an invalid first attempt and the unsent repair attempt, which also does
  not touch the ledger as uncertain). A timeout, abort or transport failure after dispatch returns
  `TIMED_OUT` / `CANCELLED` / `UNCERTAIN` with `uncertain: true` and `manualReviewRequired: true` on first and
  repair attempts.
- **No blind resend**: the request ledger records in-flight/uncertain effects and rejects a second request for
  the same effect with `UNCERTAIN_NO_BLIND_RESEND` until `runtime.resolveUncertain(requestId, resolution)`
  reconciles it manually. Invalid `resolveUncertain` arguments or non-uncertain ids return `false`/`null`
  without throwing. Already-succeeded effects reject replay with `EFFECT_ALREADY_SUCCEEDED`.
- **Stale output**: a response that arrives after timeout/cancel is archived in `StaleArchive`
  (`late-after-timeout` / `late-after-cancel`) with its controlled output bytes; a result whose
  `stillCurrent()` callback is false is returned as `STALE` and archived as `superseded` with its parsed value.
  `staleArchive.get(requestId)` / `retrieve(requestId)` return defensive copies for J2 candidate inspection,
  entries carry `adoptable: false`, and `assertStaleNotAdoptable()` always throws `STALE_NOT_ADOPTABLE`;
  stale output is never returned as success or adopted.
- **Usage and cost**: token/image/audio usage is recorded; cost is `{ kind: 'known', ... }` only when pricing
  is explicitly configured and valid, otherwise `{ kind: 'unknown', reason }` (never zero/fabricated).
  Failures and uncertain outcomes never report fabricated cost or successful evidence.
- **Media decode**: PNG must pass signature, chunk CRC, IHDR, inflate to the exact scanline size, filter bytes
  and requested dimensions; WAV must pass RIFF size, `fmt ` PCM, 48 kHz, channel/bit-depth, data length,
  frame count and non-silent peak. Shot requests larger than the decoder limits (`MAX_PNG_DIMENSION`,
  `MAX_PNG_RAW_BYTES`) are rejected before any dispatch so paid work cannot fail decode by construction.
  Image URL-only responses are rejected (no extra cross-domain fetch); only WAV output is accepted for TTS.
- **Transport hardening**: fetch uses `redirect: 'manual'`, so 3xx responses fail closed as `HTTP_ERROR`
  without following redirects; base URLs with query strings or fragments are rejected; response size limits
  (by capability) are enforced from `content-length` before reading and while streaming (oversized responses
  are cancelled and fail closed as `INVALID_RESPONSE response-too-large` without draining the body).
- **Ledger recovery interface**: `RequestLedger.serialize()` returns a JSON-safe
  `{ schema: 'mixstudio-r3/provider-ledger/v1', entries, knownRequestIds }` snapshot and
  `RequestLedger.restore(snapshot)` validates and restores it (fail-closed `LEDGER_SNAPSHOT_INVALID`), so
  B02/I01 can persist the ledger and preserve uncertain/blocked effects across restarts. B07 itself does NOT
  implement provider-side `requestId` query APIs or durable cross-process double-pay prevention; `resolveUncertain`
  is a manual reconciliation hook, and persistence/query policy belongs to B02/I01.

## Audio-kernel contract alignment

TTS WAV output is decoded by this package and carries a target `audioKernel.canonicalSpec` mirroring the real
repository `CanonicalSpec` from `packages/audio-kernel/src/audio_kernel/canonical.py` field-for-field
(snake_case): `sample_rate: 48000` (`media-core` `CANONICAL_SAMPLE_RATE`), `sample_format: 'pcm_s24le'`,
`decoder: 'ffmpeg'`, `preserve_channels: true`, `version: 'canonical_v1'` (`PREPROCESSING_VERSION`).
Because B07 does not run ffmpeg or the audio-kernel canonicaliser, `TtsValue.audioKernel` explicitly reports
`canonicalized: false` and `adapterGap: 'B05'`; full audio-kernel consumption/canonicalisation is handed to
B05 and is NOT claimed as consumed here. No invented camelCase fields are exposed as `canonicalSpec`.

## Fixture separation

Offline fixtures live only under `mixstudio/tests/B07/fixtures/` with a manifest and per-scenario metadata
declaring `fixture: true`, `synthetic: true`, `realEvidence: false`. Fixture mode requires a transport marked
`kind: 'fixture'` with `fixtureManifest { fixture: true, realEvidence: false, label }`; live mode rejects
injected transports. Fixture outcomes are always `fixture: true`, `realEvidence: false` and
`assertLiveEvidence()` throws `NOT_LIVE_EVIDENCE` for them. The provider package itself embeds no fixture
content and never touches global `fetch` in fixture mode.

Fixture tests cover two different requirements producing different validated plans, generated PNG/WAV files
decoding from disk, missing config, bad responses, timeout, cancellation, late/stale output with retained
artifacts, uncertain requests, invalid resolution, malformed snapshots, bad image/audio output, pricing and
secret redaction. Live two-requirement verification is executed only when a host-authorized endpoint is
configured; otherwise it is explicitly `NOT_RUN`.

## Verification

From `mixstudio/`: `npm run lint`, `npm run typecheck`, `npm run test:task -- B07`, `npm run build`,
`git diff --check`.
