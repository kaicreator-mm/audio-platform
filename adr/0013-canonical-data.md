# ADR-0013: One definition of "serialisable"

Status: accepted
Extends ADR-0010

## Context

There were two, and they disagreed. `freeze()` advertised "JSON-ish data" and
accepted `Decimal`, `set`, `frozenset` and non-string keys. `cache_key` then
called `json.dumps` and raised. An object could be constructed successfully and
fail much later, at hash time, far from the cause.

Provenance needs serialisation that is **unique, stable and repeatable**.
Immutability in Python memory is not sufficient.

## Decision

`canonical_data` owns the allow-list and the encoder. `freeze()` validates
against it at construction: **if it can be frozen it can be hashed.**

Allowed: `null`, `bool`, `int`, finite `float`, `str`, list/tuple, string-keyed
mapping.

Rejected, with reasons:

| Type | Why |
|---|---|
| `set` / `frozenset` | no defined order, so no stable encoding |
| `Decimal` | would need an encoding convention; forbid until one is needed |
| `NaN` / `Infinity` | not representable in strict JSON |
| non-string keys | ordering and encoding both ambiguous |

`content_hash()` is the only hasher. **Modules must not call `json.dumps` for a
hash** — two encoders means two hashes for the same content the first time an
option diverges.
