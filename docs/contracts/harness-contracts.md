# Harness contracts — frozen by P0-02

> Status: FROZEN (v1) · Owner task: `docs/implementation/v1.5/tasks/P0/P0-02_Freeze_Domain_Harness_Contracts.md`
> Decision record: `adr/0033-audio-harness-contract-freeze.md`
> Normative source: `packages/audio-harness/src/audio_harness/contracts/` (Python dataclasses + generated JSON Schemas)
> Executable freeze: `tests/test_harness_contracts.py`, `tests/test_harness_rule_contracts.py`,
> `tests/test_harness_form_contracts.py`, `tests/test_harness_evidence_contracts.py`

The Harness contracts are framework-neutral: `packages/audio-harness` depends on
no workspace package and no third-party framework. Everything below is the
surface P0-03..P0-14 may build against **in parallel**. Changing it is a
`CONTRACTS_VERSION` bump plus a new ADR — never a silent edit.

## 1. Schema identity

Every payload's first key is `"schema"`, a versioned identity string:

| Constant | Identity | Record |
|---|---|---|
| `SCHEMA_PACKAGE` | `apx.harness.package/v1` | `HarnessPackage` |
| `SCHEMA_VERSION` | `apx.harness.version/v1` | `HarnessVersion` |
| `SCHEMA_ALIAS` | `apx.harness.alias/v1` | `HarnessAlias` |
| `SCHEMA_SNAPSHOT` | `apx.harness.snapshot/v1` | `HarnessSnapshot` |
| `SCHEMA_PRIMITIVE` | `apx.harness.primitive/v1` | `HarnessPrimitive` |
| `SCHEMA_RESOLVED_PRIMITIVE` | `apx.harness.resolved-primitive/v1` | `ResolvedPrimitive` |
| `SCHEMA_RULE` | `apx.harness.rule/v1` | `Rule` |
| `SCHEMA_FORMSPEC` | `apx.harness.formspec/v1` | `FormSpec` |
| `SCHEMA_OPERATION_EVIDENCE` | `apx.harness.operation-evidence/v1` | `OperationEvidence` |
| `SCHEMA_SOURCE_REF` / `SCHEMA_APPLICABILITY` / `SCHEMA_REVIEW_METADATA` / `SCHEMA_FORM_FIELD` / `SCHEMA_FORM_OPTION` | nested value records | — |

`CONTRACTS_VERSION = "1"`. Draft-2020-12 JSON Schemas for all of the above are
generated into `hc.CONTRACT_SCHEMAS` (keyed by the identity's record name) and
can never drift from the payload engine — a test enforces coverage in both
directions.

Serialization rules:

- `to_payload(record)` / `from_payload(cls, payload)` are the only codec.
  Decoding is strict: unknown schema identity → `SchemaVersionError`; unknown,
  missing or authoring-only fields → `ContractValidationError` (then the
  constructor re-validates everything).
- `canonical_json_bytes` / `content_hash` mirror `media_core.canonical_data`
  byte-for-byte (known-answer test pinned).
- Timestamps are RFC-3339 with explicit offset; identifiers are lowercase
  dotted tokens; versions are semver `MAJOR.MINOR.PATCH`.

## 2. Registry identity: Package / Version / Alias

- `HarnessPackage(package_id, display_name, description, depends_on, ...)`
  — self-dependencies rejected; cross-package cycle detection belongs to the
  compiler (P0-04).
- `HarnessVersion(package_id, version, status, execution_mode, risk_level,
  primitive_ids, created_at, created_by, updated_at=None)`
  — `version_id` is derived as `"{package_id}@{version}"` and IMMUTABLE.
  `transition(to, at)` returns a NEW record along the frozen state machine and
  raises `LifecycleViolation` otherwise.
- `HarnessAlias(package_id, alias, version_id, updated_at, updated_by)`
  — mutable pointer; `AliasKind = {active, shadow, candidate}`; cannot point
  outside its own package. Operations resolve the alias ONCE and pin a
  concrete version/snapshot (P0-05); alias movement never affects a running
  operation.

Lifecycle (`ALLOWED_LIFECYCLE_TRANSITIONS`), frozen:

```text
DRAFT → PROPOSED → REVIEWED → VALIDATED → SHADOW → ACTIVE → DEPRECATED
   (any state from PROPOSED on may jump straight to DEPRECATED)
ACTIVE is reachable ONLY from SHADOW  → a Proposal can never become ACTIVE directly
```

`ExecutionMode = {advisory, assisted, auto_with_gates, rule_automated}`;
`DEFAULT_EXECUTION_MODE = assisted` (new harnesses never default to AUTO).
`RiskLevel = {low, medium, high}`.

## 3. Primitives and the authoring/runtime split

`PrimitiveKind` (16, closed): `workflow, technique, pattern, decision_model,
constraint, standard, heuristic, convention, preference, creative_exception,
validation, checklist, failure_mode, remediation, anti_pattern, example`.

`Authority` (9, closed): `hard, conditional, suggestion, candidate, context,
preference, creative_exception, procedural, descriptive`.

The kind → authority interlock (`KIND_ALLOWED_AUTHORITIES`) is frozen; the
load-bearing rows:

| Kind | Allowed authority | May bind rules (`RULE_BEARING_KINDS`) |
|---|---|---|
| standard / constraint | hard only | yes (hard ⇒ MUST bind ≥1 rule) |
| technique | conditional, suggestion | yes |
| workflow / decision_model / validation / checklist | procedural | no |
| pattern | candidate only | **no — never** |
| convention / preference / creative_exception / heuristic / example | context / preference / creative_exception / suggestion / descriptive | no |

So Pattern/Convention/Preference/CreativeException/Heuristic/Example are
structurally incapable of carrying or executing a Rule (PRD §9; ADR hard
invariant 8).

- `HarnessPrimitive` = authoring record. Authoring-only fields
  `notes / review / confidence` (plus lifecycle `status`) exist on the
  dataclass; the three authoring-only ones NEVER appear in payloads, JSON
  Schemas or content hashes.
- `ResolvedPrimitive` = runtime record inside a snapshot; no authoring fields.
- `Applicability` = deterministic filter facets
  (`task_kinds, scopes, asset_types, required_capabilities, preconditions`) —
  P0-04's stage-1 filter runs on these BEFORE any AI selection.
- `SourceRef(ref, kind)` + `SourceKind` (9 closed categories) — provenance is
  mandatory for authoritative facts.

## 4. Snapshot

`HarnessSnapshot(snapshot_id, package_id, version_id, compiler_version,
compiled_at, primitives, rules, required_tools, provenance_refs,
content_hash)`:

- `version_id` must pin its own package (`"{package_id}@{version}"`).
- primitive ids and rule ids are unique within the snapshot.
- `content_hash` = canonical hash of the whole payload except the hash field;
  `verify_integrity()` recomputes and detects any tampering. Identity is
  immutable (release gate HARN-01/HARN-02).

## 5. Typed JSON Rule AST

Rules are DATA. The complete operator set (P0-06 implements exactly this; no
dynamic registration):

| Operator | Arity | Notes |
|---|---|---|
| `all`, `any` | ≥1 | condition nodes |
| `not` | =1 | condition node |
| `exists` | =1 | a `var` node |
| `in` | =2 | second arg: list literal or `var` |
| `==`, `!=`, `>`, `>=`, `<`, `<=` | =2 | condition nodes |
| `{"var": path}` | — | leaf; plain dotted path; **inline defaults forbidden** |

Budgets are contract constants: `MAX_AST_DEPTH = 16`, `MAX_AST_NODES = 128`.

`Rule(rule_id, name, condition, missing_input_policy, severity, created_at,
description="")` with `MissingInputPolicy = {unknown, not_applicable, fail}`
(PASS is unrepresentable — a missing measurement never defaults to PASS) and
`RuleSeverity = {info, warning, blocking}`.

## 6. FormSpec

`FormWidget` allowlist (PRD 18.2, closed): `single_select, multi_select,
toggle, number, range, tag_picker, asset_picker, version_picker,
reference_picker, waveform_region, comparison, decision_table, text_short,
explanation, risk_notice`.

`FormField(field_id, widget, label, value_schema, required=True, options=(),
presentation={}, help_text="")`:

- `value_schema` is a JSON Schema declaration with `type` restricted to
  `{string, number, integer, boolean, array}` — objects are not expressible
  form values. The SERVER is the authoritative validator of submissions
  (P0-07); deep submission validation does not live here.
- `presentation` holds inert snake_case scalar hints only; handler-style keys
  (`on*`) and code/network keys (`html, script, href, src, template, ...`) are
  forbidden, so an LLM cannot inject markup or behaviour.

`FormSpec(formspec_id, title, description, fields)` with ≥1 field and unique
field ids. An LLM may produce this shape and nothing else; rendering is
deterministic (P0-10).

## 7. Operation evidence DTO

`OperationEvidence(operation_id, trace_id, harness_snapshot_id, outcome,
created_at, inputs, observations, decisions, tool_calls, outputs, validations,
human_overrides, ai_runtime_operation_id=None)`:

- `EvidenceOutcome = {completed, iterated, escalated, failed, cancelled}`.
- Section order/keys are frozen (`EVIDENCE_SECTIONS`); entries are free-form
  canonical JSON mappings (the chain's shape is frozen, its content is domain
  data).
- `harness_snapshot_id` is mandatory (production runs against a pinned
  snapshot); `ai_runtime_operation_id` is optional (deterministic-only
  operations exist). This DTO is what P0-09 read models and P0-14 replay map
  onto — no second event store.

## 8. Error taxonomy

`ContractValidationError(ValueError)` — value violates a frozen rule ·
`SchemaVersionError(ValueError)` — payload identity mismatch ·
`LifecycleViolation(ValueError)` — illegal lifecycle jump ·
`CanonicalizationError(TypeError)` — no stable strict-JSON encoding.
