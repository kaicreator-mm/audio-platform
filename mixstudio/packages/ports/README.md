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

- **Limits**: `MAX_DEPTH = 256`, `MAX_BYTES = 1000000`, `MAX_ABS_NUMBER = 9007199254740991` are defined in
  `contract/schema-v1.definition.json` (`limits`) and exported identically by both generated modules.
  Depth counts containers with root container depth 1 (scalar root depth 0); depth and byte size are checked
  iteratively before recursion in the raw reader, parsed-object validators and `canonicalJson`. Raw text
  size is its UTF-8 byte length; parsed-object/`canonicalJson` size is the UTF-8 byte length of canonical
  JSON. Over-limit inputs fail closed (`max-depth-exceeded` / `max-bytes-exceeded`; `canonicalJson` throws
  `MAX_DEPTH_EXCEEDED` / `MAX_BYTES_EXCEEDED`). Cyclic in-memory values fail closed as `cyclic-value`; no
  `RangeError`/`RecursionError` may escape.
- **Numbers and ticks**: tick/revision/sampleRate integer fields (`Span.start/end`, `Clip.sourceIn`,
  `Task.planRev`, `Command.expectedRev`, `ProjectSpec.sampleRate`, etc.) accept only safe-integer raw tokens
  (`150.0`, `3.0`, `48000.0` are rejected as `not-safe-integer`). Free-form `transforms` accept both safe
  integers and finite decimals (`0.5`, `1.0`, `1e-7`, `1.5e2`, `-0.5`); NaN, Infinity, integers outside
  ±9007199254740991, out-of-range decimals (`1e16`), and raw decimal tokens that underflow to zero
  (`1e-400`) fail closed as `not-safe-integer`. Canonical numbers use a language-independent decimal
  normalization (safe integers as decimal; finite floats via exact shortest decimal digits with JS-style
  exponent/fixed thresholds, `-0` -> `0`, e.g. `1.0` -> `1`, `1.5e2` -> `150`, `1e-7` -> `1e-7`), so raw
  and in-memory values hash identically; `canonicalJson` rejects unsafe/non-finite values with
  `CANONICAL_NON_SAFE_NUMBER`. All tick values are non-negative safe integers; `Span` is half-open
  `[start, end)` with `end > start`; `[288000, 432000)` is exactly frames `[150, 225)` at 12 s / 25 fps /
  48 kHz (`timebase=48000`, `ticksPerFrame=1920`).
- **Canonical strings**: `canonicalJson`/`canonical_json` match JS `JSON.stringify` UTF-16 semantics:
  quotes/backslashes/controls use the same escapes, lone surrogates are escaped as `\ud800`-style ASCII,
  valid surrogate pairs/emoji/Chinese stay literal UTF-8, and object keys sort by UTF-16 code units.
  Python never raises `UnicodeEncodeError` on lone surrogates.
- **Host raw JSON boundary**: Host ingress MUST pass raw JSON text through `parseContractJson`
  (TypeScript) / `parse_contract_json` (Python), or through the raw-string validators /
  `validateRawJson` / `validate_raw_json` which use it internally. Do not parse wire JSON with stdlib
  `JSON.parse` / `json.loads` and then validate: those parsers lose the number-token kind (`150.0` vs
  `150`), disagree on unsafe integers and lone-surrogate strings, and bypass the shared limits. The raw
  reader returns token-typed numbers (`ParsedJsonFloat` for decimal/exponent tokens; plain safe integers
  for integer tokens) so later validation still rejects float tokens in integer-only fields while accepting
  them in `transforms`. Persist/hash only parsed values through `canonicalJson`/`canonical_json`.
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
