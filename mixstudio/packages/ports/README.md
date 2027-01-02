# @mixstudio/ports — R3 schema v1 contract

Single-authority contract for MixStudio R3 (MSR3-A02). The L3 engineering contract is frozen as data in
`contract/schema-v1.definition.json`; TypeScript and Python validators are generated from it. Do not edit
generated files by hand.

## Files

- `contract/schema-v1.definition.json` — authoritative types, discriminants, IPC/event shapes, error table,
  and semantic rules (UTF-8 JSON).
- `scripts/generate-contracts.mjs` — Node 24 generator (no external dependencies).
- `scripts/templates/engine.ts.tmpl`, `scripts/templates/engine.py.tmpl` — shared runtime engine templates.
- `src/index.ts` — generated TypeScript types, runtime validators and helpers (`@mixstudio/ports` entry).
- `python/src/mixstudio_ports/` — generated Python counterpart (`schema_v1.py`, `__init__.py`) plus a thin
  batch CLI (`__main__.py`) used by the TS<->Python parity test.
- `contract/generation-manifest.json` — definition and generated-file SHA-256 digests.

## Regenerate and drift guard

Run from `mixstudio/`:

```bash
node packages/ports/scripts/generate-contracts.mjs
node packages/ports/scripts/generate-contracts.mjs --check
```

`--check` fails closed on any drift between the definition and either generated counterpart.

## Frozen semantics

- **Numbers and ticks**: every JSON number in contract inputs, including free-form `transforms`, must be a
  safe integer (`Number.isSafeInteger` / Python `int` within ±9007199254740991, never `bool`/`float`).
  `canonicalJson` and all hashing reject floats and integers outside that range on both ends. Wire/raw JSON
  text must additionally use integer number tokens only: `parseContractJson` (Python
  `parse_contract_json`) rejects decimal/exponent tokens such as `150.0`, `3.0`, `48000.0` and unsafe
  integer tokens such as `9007199254740993` anywhere in the document, and all validators accept either a
  parsed value or a raw JSON string; `validateRawJson` (Python `validate_raw_json`) parses and validates a
  named contract type from raw text. All tick values (`Span.start/end`, `Clip.sourceIn`, `Task.planRev`,
  `Command.expectedRev`, frame conversions) are non-negative safe integers. `Span` is half-open
  `[start, end)` with `end > start`; `[288000, 432000)` is exactly frames `[150, 225)` at 12 s / 25 fps /
  48 kHz (`timebase=48000`, `ticksPerFrame=1920`).
- **Core types**: `Span`, `Ref`, `Clip`, `Link`, `Task`, `Plan` follow L3 field names exactly; empty IDs,
  malformed digests, unknown fields, dangling references, duplicate IDs/links, self-links and dependency
  cycles fail closed (`INVALID_SCHEMA` / `INVALID_PLAN`).
- **Commands**: discriminated union on `type` with `EditClip`, `SetFact`, `Plan`, `RevisePlan`, `Confirm`,
  `Cancel`, `Retry`, `Accept`, `Reject`, `Undo`, `Redo`, `Export`. `planDigest` is required for
  `RevisePlan`, `Confirm`, `Accept`, `Export` and, when present, must match the host context.
- **Scope**: tokens match `(project|track|clip|task|resource|fact|export):<id>`; every command requires
  `project:<projectId>` plus object scopes derived from its payload (for example `clip:<clipId>`,
  `fact:<field>`, `task:<taskId>`, `export:<projectId>`). Every token must be granted by
  `authorizedScope`; wildcards, cross-project tokens, missing required tokens and locked scopes fail closed
  (`DENIED` / `LOCKED`).
- **Revision/idempotency**: `expectedRev` must equal `currentRev` (`STALE_REV`). `computeInputHash`
  canonicalizes `{projectId, expectedRev, type, payload, scope, planDigest?}` (excluding `id`, SHA-256);
  `decideIdempotency` returns `NEW` / `REPLAY` / `CONFLICT` (`IDEMPOTENCY_CONFLICT`).
- **Events**: discriminated union on `type`; each event binds `projectId`, `commandId`, matching event type,
  `inputHash`, `planDigest` presence/value and body equality with the command payload.
  `EVENT_CONTRACT_MISMATCH` is a first-class error code mapped to HTTP-like status `422` in the error table.
- **IPC**: discriminated requests on `op` (`CreateProject`, `GetProject`, `ImportMedia`, `GetMedia`,
  `SubmitCommand`, `StreamEvents`, `Chat`) and strict `status: ok|error` responses with mapped HTTP-like
  error codes/statuses (including `EVENT_CONTRACT_MISMATCH -> 422`); SSE frames bind `id` to `data.seq`.
  `Chat` only proposes commands and requires authorized project scope.

## Verification

From `mixstudio/`: `npm run test:task -- A02` runs TS acceptance tests plus the TS<->Python parity check
(which spawns `uv run --locked --group dev python -m mixstudio_ports`). Python-side tests live in
`mixstudio/tests/A02/python/` and are run from the repository root with:

```bash
uv run --locked --group dev ruff check mixstudio/packages/ports/python mixstudio/tests/A02/python
uv run --locked --group dev pytest -q mixstudio/tests/A02/python
```

The three JSON files under `mixstudio/tests/A02/fixtures/` are synthetic contract vectors (广告 / 纯音频 /
已有媒体改编) marked `fixture: true` and `realEvidence: false`; they are never real media, provider or
acceptance evidence.
