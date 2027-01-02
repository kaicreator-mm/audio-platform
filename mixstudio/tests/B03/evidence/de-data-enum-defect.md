# Locked @kaicreator/de-data enum-schema defect and B03 adaptation

## Subject

- Task: MSR3-B03 (`#9`) · Elements 消费
- Locked source repo: `kaicreator-mm/domain-elements`
- Pinned source SHA: `652f0e118288c279724df4b3f07f2af2b3fa4a23`
- Package: `@kaicreator/de-data@0.1.0-alpha.12`
- Locked artifact: `kaicreator-de-data-0.1.0-alpha.12.tgz`
  - sha256: `cc743608adc8a7f53265c093f07a72b7434b93d99d7b6f2796a8a64920a30c20`
  - contentSha256: `9f48c877545f174c972762757b11621db643b2abcfdcf4a7bb94de25331b6532`
- Exact source path: `packages/data/task-view.mjs`
- Durable reference: `https://github.com/kaicreator-mm/domain-elements/blob/652f0e118288c279724df4b3f07f2af2b3fa4a23/packages/data/task-view.mjs#L20`
- No upstream repository, lockfile or artifact was modified by B03.

## Defect

`packages/data/task-view.mjs` line 20, inside `checkSchemaStructure`:

```js
if('enum' in schema)check(Array.isArray(schema.enum)&&schema.enum.length>0&&
  schema.enum.length<=256&&new Set(schema.enum).size===schema.enum.length,'SCHEMA')
```

`check` is not defined anywhere in `task-view.mjs` (or imported). `schemaValid(schema)` wraps
`checkSchemaStructure(schema)` in `try { ...; return true } catch { return false }`, so the
`ReferenceError: check is not defined` is swallowed and every schemas containing `enum` is
treated as invalid. `normalizeContract` then throws `TypeError` with code `SHAPE` for any contract
whose schema contains an `enum` property - even when there are no facts or requirements.

## Reproduction

Committed script: `mixstudio/tests/B03/evidence/repro-de-data-enum.mjs`

```sh
node tests/B03/evidence/repro-de-data-enum.mjs
```

Minimal input: one `product-price` data contract whose schema contains
`currency: { type: 'string', required: true, enum: ['CNY', 'USD'] }`, empty requirements/facts.

Observed output on the locked package:

```json
{"defect":"DE_TASK_VIEW_ENUM_CHECK_UNDEFINED","code":"SHAPE","message":"SHAPE"}
```

The script is also executed by `tests/B03/evidence.test.ts` on every B03 test run, and that test
asserts this document contains the exact pinned SHA/path and adaptation description.

## B03 adaptation (no copied validator, no upstream change)

1. MixStudio contracts keep the authoritative `currency` enum (`CNY`/`USD`); length constraints
   are **not** treated as equivalent to an enum.
2. `assessTaskData` (`packages/elements/src/index.ts`) extracts top-level `enum` constraints from
   each contract schema visible in the current project scope, validates matching fact values in
   the data path itself (matching by contractRef; when contractRef is omitted, against
   every visible contract enum constraint on a field present in the fact value), and records any violating fact in `invalidRefs` (`{id, version}`). The
   locked DE `assessData` then marks that fact invalid and returns `gap.reason = 'invalid'` /
   `availability = 'blocked'`; a mixed set of valid and JPY facts keeps the valid fact ready.
   Visibility uses the same OR logic as the locked DE (`scope === wanted || id === wanted`
   for record scopes), so conflicting `record.scope`/`scope.id` values still enforce the
   enum in the data path; non-string or malformed scopes fail closed with `SHAPE`.
   Foreign-project facts/contracts are filtered by the current project scope; caller
   `readableScopes` is neither accepted nor forwarded.
3. Before calling the locked `assessData`, the adapter passes a deep-cloned contract whose schema
   has only a valid top-level `enum` array removed (types, `required`, units, selectors,
   verification policy and all other DE checks stay in DE). A non-array or malformed `enum` is
   never stripped into a valid schema: the adapter throws `ElementsError('SHAPE')`, so a JPY fact
   cannot become ready. This avoids the undefined `check` path while the enum decision above
   remains enforced fail-closed by the adapter.
4. Proposal and template paths do not use `task-view`; their enum validation stays in
   `@kaicreator/de-core/fields` via `reduceProposal` / `validateTemplate`. Negative tests cover
   `currency: 'JPY'`: proposal edit/preview report `ENUM`, confirm yields `INVALID_FIELDS` and no
   `createIntent`; template prefill `JPY` reports `PREFILL`.

## Feedback suggestion (upstream domain-elements)

Define `check` in `packages/data/task-view.mjs` (or replace the call with an explicit
`if (!(...)) fail('SCHEMA')`) and add a data-contract enum test asserting a `JPY` fact is blocked
while `CNY`/`USD` stay ready. Until an upstream revision and new lock are accepted, B03 keeps the
adaptation above.

## TASK_LEARNING

`TASK_LEARNING=MATERIAL_DEFECT_FOUND` - durable exact-SHA reference:
`domain-elements@652f0e118288c279724df4b3f07f2af2b3fa4a23` `packages/data/task-view.mjs#L20`
(committed in this file and re-executed by `tests/B03/evidence.test.ts`).
