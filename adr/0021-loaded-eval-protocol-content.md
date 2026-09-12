# ADR-0021: A ready eval protocol is loaded content, never a supplied hash

Status: accepted
Extends ADR-0018
Supersedes ADR-0018 for construction and verification of `protocol_hash`

## Context

ADR-0018 made `protocol_hash` part of `spec_hash`, but the implementation let a
caller construct `EvalProtocol(ref, any_64_hex_string)`. It neither read the
referenced protocol nor derived the hash from content. An arbitrary hash could
therefore bypass the human-protocol stop while preserving the appearance of
content binding.

## Decision

The public `EvalProtocol(ref)` constructor creates only a pending protocol.
Ready protocols are created through `eval_harness.exchange.load_protocol`,
which:

1. accepts a durable repository-relative POSIX reference and an explicit root;
2. reads strict UTF-8 JSON, rejecting duplicate keys and non-finite constants;
3. requires a top-level object; and
4. freezes the parsed content and derives `protocol_hash` with
   `media_core.content_hash`.

There is no caller-supplied hash field. The immutable loaded content is the
snapshot evaluated by the spec; the reference is its locator. Reloading changed
file content produces a different protocol hash and spec hash. Stable remote
URIs remain pending until a real, authenticated fetch mechanism is designed.

Because the spec's construction and readiness semantics change,
`SPEC_SCHEMA` advances to `apx.eval-spec/v2`. Checked-in product specs remain
pending until humans write and review their protocol files. Clearly labelled
test fixture protocols exercise mechanics only.

## Rejected alternatives

- **Continue accepting a claimed hash:** a hash not derived by the program is an
  assertion, not a content binding.
- **Hash raw file bytes:** insignificant JSON whitespace would change identity
  and would introduce a second canonical encoder.
- **Load protocols inside every `evaluate()` call:** makes evaluation dependent
  on process working directory and allows the file to change underneath an
  immutable run.
- **Invent the three Burmese protocols now:** rating anchors and native-speaker
  instructions are human inputs.

## Consequences

- A ready in-memory spec carries the exact deeply immutable protocol content
  from which its hash was computed.
- Test code must load a checked-in synthetic fixture instead of typing a hash.
- Product PASS/Evidence remains blocked at the intended human boundary.

