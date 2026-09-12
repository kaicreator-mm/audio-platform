# audio-harness instructions

Scope: `packages/audio-harness/**`.

Framework-neutral Music & Audio Domain Harness bounded context. It depends on
NO workspace package and NO third-party framework: FastAPI / SQLAlchemy /
React / Pydantic stay out. Other packages import `audio_harness.contracts`;
this package never imports them.

- `contracts/` is the P0-02 contract freeze. Changing a frozen vocabulary,
  payload field, schema identity or lifecycle edge is a `CONTRACTS_VERSION`
  bump with a new ADR, not a refactor.
- HarnessVersion / HarnessSnapshot identity is immutable; aliases are mutable;
  an AudioOperation pins a concrete snapshot (P0-05).
- Authoring state (`notes` / `review` / `confidence`) never travels in contract
  payloads and never changes content hashes.
- Rules are typed JSON AST evaluated by the deterministic server evaluator
  (P0-06). No eval/exec/subprocess/filesystem/network, ever.
- Pattern / Convention / Preference / CreativeException / Heuristic / Example
  can never gain rule authority or bind rules.
- Cairn, dx-service and AI Runtime do not appear here; consumers integrate them
  behind explicit ports. Ports are typed seams only (P0-08:
  `audio_harness.ai_runtime` defines `AIExecutionPort`) -- no AI Runtime /
  Cairn / dx implementation, client, endpoint or protocol ever enters this
  package.
