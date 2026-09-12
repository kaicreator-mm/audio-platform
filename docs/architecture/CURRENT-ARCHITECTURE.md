# Current Architecture — v1.6

The current system is standalone-first:

```text
Ops Web -> Ops API -> application/use cases -> SQLite -> durable jobs
                                      |          |
                                      |          +-> local executor / DB worker
                                      +-> local filesystem

Domain Harness -> AudioOperation -> ActionPlan -> Capability Registry -> providers
```

PostgreSQL and S3 are optional adapters. Playwright is an optional test tool. Redis/RQ is superseded by ADR-0034.

See `../../ARCHITECTURE.md` and `../product/PRD-v1.6.0.md` for the canonical current design.
