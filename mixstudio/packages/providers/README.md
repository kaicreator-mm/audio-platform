# @mixstudio/providers — MSR3-B07 provider ports

Real structured LLM planning, shot image generation and TTS adapters behind bound capabilities, with strict
plan validation, timeout/cancellation, receipts, usage and explicit unknown cost, stale output archiving,
no blind resend of uncertain requests, media decode validation, host-only secrets and fixture isolation.

Source: `src/index.ts` (single entry, exported through `package.json`). Tests and offline fixtures live in
`mixstudio/tests/B07/`.

## Capabilities and tool registry

`createToolRegistry()` registers three provider tools and rejects fixture tools unless a registry is created
with `{ allowFixtures: true }`:

| capability | tool id | outputs | verification |
|---|---|---|---|
| `llm.plan` | `provider.llm.structured@1.0.0` | `application/json` | proposal schema v1, strict plan rules, `@mixstudio/ports` `validatePlan` |
| `image.shot` | `provider.image.shot@1.0.0` | `image/png` | strict base64, full PNG decode (CRC, inflate, filters, dimensions), dimension match |
| `audio.tts` | `provider.audio.tts@1.0.0` | `audio/wav` | full RIFF/WAV PCM decode, 48 kHz audio-kernel canonical timeline, non-silent |

Each descriptor records schema version, supported inputs/outputs, determinism, effect, cost model, timeout,
AbortSignal cancellation, verification steps and the external data scope. `runtime.bindCapability()` requires
a registered capability plus `project:<id>` and `task:<id>` scope tokens and returns a binding carrying
tool id/version; every request re-checks the binding against project/task and capability.

## Structured proposal and plan validation

`validatePlanProposal(raw, context)` accepts an object or raw JSON text (strict parser: rejects duplicate keys,
float tokens in integer fields, unsafe numbers, over-limit input) and returns a validated `PlanProposal` plus a
schema-v1 `Plan` from `@mixstudio/ports`. It fails closed on:

- missing/wrong `schemaVersion`, unknown or missing fields at every level;
- duplicate task/placement IDs, task/clip ID collisions, duplicate edges;
- cycles and self dependencies, dangling dependencies or link endpoints, self links, missing targets;
- unknown capabilities, effect/capability mismatches;
- provider tasks without source inputs, references not present in `project.sourceRefs`/`knownRefs`;
- spans out of `[0, durationTicks)`, invalid span order, negative `sourceIn`, off-frame boundaries and visual
  roles in audio-only mode;
- locked targets/placements without matching `unlockAuthorization`;
- exceeding `maxTasks`, `maxClips` or known `maxCostMinorUnits`; unknown capability costs stay explicit as
  `{ kind: 'unknown' }` instead of being treated as zero.

The LLM request carries only a minimized whitelist projection (project id/mode/spec, brief, requirement,
planRev, refs, capability list, budget, locks, plan digest). Invalid model output gets at most one correction
request with the validation errors; if it is still invalid the outcome is `FAILED INVALID_PROPOSAL` with
`manualReviewRequired: true` (never success). Only envelope-level bad responses (missing/invalid usage,
truncated finish reason, non-JSON body, invalid UTF-8) return `INVALID_RESPONSE` without a correction request.

## Host configuration and browser boundary

Secrets and endpoints are read only in the Node Host environment with explicit `MIXSTUDIO_*` variables; no
ambient vendor keys (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `MINIMAX_API_KEY`, ...) are consulted. Reading
configuration in a browser-like environment fails with `BROWSER_SECRET_FORBIDDEN` (`window`/`document`
present or `{ runtime: { isBrowser: true } }`). `redactHostProviderConfig()` never returns API keys.

Live mode requires `MIXSTUDIO_PROVIDER_MODE=live`, `MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED=1`, https base URLs
(http only for explicit loopback with `MIXSTUDIO_PROVIDER_ALLOW_HTTP_LOOPBACK=1`) and per-capability config:

- `MIXSTUDIO_LLM_BASE_URL`, `MIXSTUDIO_LLM_API_KEY`, `MIXSTUDIO_LLM_MODEL`;
  optional `MIXSTUDIO_LLM_MAX_OUTPUT_TOKENS`, `MIXSTUDIO_LLM_TIMEOUT_MS`;
  optional pricing `MIXSTUDIO_LLM_PRICE_{INPUT,OUTPUT}_MINOR_PER_MILLION`, `MIXSTUDIO_LLM_PRICE_CURRENCY`.
- `MIXSTUDIO_IMAGE_BASE_URL`, `MIXSTUDIO_IMAGE_API_KEY`, `MIXSTUDIO_IMAGE_MODEL`;
  optional `MIXSTUDIO_IMAGE_TIMEOUT_MS`, `MIXSTUDIO_IMAGE_PRICE_PER_IMAGE_MINOR`, `MIXSTUDIO_IMAGE_PRICE_CURRENCY`.
- `MIXSTUDIO_TTS_BASE_URL`, `MIXSTUDIO_TTS_API_KEY`, `MIXSTUDIO_TTS_MODEL`, `MIXSTUDIO_TTS_VOICE`;
  optional `MIXSTUDIO_TTS_TIMEOUT_MS`, `MIXSTUDIO_TTS_PRICE_PER_1000_CHARS_MINOR`, `MIXSTUDIO_TTS_PRICE_CURRENCY`.

`evaluateLiveGate(env)` returns `READY` only when live mode is explicitly authorized and all three endpoints
are configured. Otherwise it returns `NOT_RUN` (mode/authorization/endpoints absent) or `BLOCKED` (invalid
configuration), and no live verification is claimed. Tests never perform paid or cross-domain calls without
that explicit configuration; the current B07 run is `B07_LIVE=NOT_RUN`.

## Reliability semantics

- **Request identity and receipts**: each external request carries `x-mixstudio-request-id`, `idempotency-key`
  and `x-mixstudio-capability`; receipts record our request id, provider request id, HTTP status, model,
  send/receive timestamps and latency. `effectKey = sha256(project, task, capability, inputDigest, toolVersion,
  attemptIntent)`.
- **Timeout / AbortSignal**: pre-send aborts return `CANCELLED` with `uncertain: false` and send nothing; a
  timeout or abort after dispatch returns `TIMED_OUT`/`CANCELLED` with `uncertain: true`.
- **No blind resend**: the request ledger records in-flight/uncertain effects and rejects a second request for
  the same effect with `UNCERTAIN_NO_BLIND_RESEND` until `runtime.resolveUncertain(requestId, resolution)`
  reconciles it (or manual handling). Already-succeeded effects reject replay with `EFFECT_ALREADY_SUCCEEDED`.
- **Stale output**: a response that arrives after timeout/cancel is archived in `StaleArchive`
  (`late-after-timeout` / `late-after-cancel`) and never returned as success; a result whose `stillCurrent()`
  callback is false is returned as `STALE` and archived as `superseded`, not committed.
- **Usage and cost**: token/image/audio usage is recorded; cost is `{ kind: 'known', ... }` only when pricing
  is explicitly configured, otherwise `{ kind: 'unknown', reason }` (never zero/fabricated). Failures and
  uncertain outcomes never report fabricated cost or successful evidence.
- **Media decode**: PNG must pass signature, chunk CRC, IHDR, inflate to the exact scanline size, filter bytes
  and requested dimensions; WAV must pass RIFF size, `fmt ` PCM, 48 kHz, channel/bit-depth, data length,
  frame count and non-silent peak. Image URL-only responses are rejected (no extra cross-domain fetch); only
  WAV output is accepted for TTS, with the audio-kernel canonical spec (`sampleRate 48000`, `pcm_s16le/24/32`,
  `canonical_v1`, integer frame ticks).

## Fixture separation

Offline fixtures live only under `mixstudio/tests/B07/fixtures/` with a manifest and per-scenario metadata
declaring `fixture: true`, `synthetic: true`, `realEvidence: false`. Fixture mode requires a transport marked
`kind: 'fixture'` with `fixtureManifest { fixture: true, realEvidence: false, label }`; live mode rejects
injected transports. Fixture outcomes are always `fixture: true`, `realEvidence: false` and
`assertLiveEvidence()` throws `NOT_LIVE_EVIDENCE` for them. The provider package itself embeds no fixture
content and never touches global `fetch` in fixture mode.

Fixture tests cover two different requirements producing different validated plans, generated PNG/WAV files
decoding from disk, missing config, bad responses, timeout, cancellation, late/stale output, uncertain
requests, bad image/audio output, unknown cost and secret redaction. Live two-requirement verification is
executed only when a host-authorized endpoint is configured; otherwise it is explicitly `NOT_RUN`.

## Verification

From `mixstudio/`: `npm run lint`, `npm run typecheck`, `npm run test:task -- B07`, `npm run build`,
`git diff --check`.
