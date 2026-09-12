# Architecture Decision Records

ADRs are accepted decisions expensive to reverse. They are not task logs.

Existing ADR 0001–0032 remain historical/current architecture decisions from the pre-v1.5 platform and internal-app work.
Do not rewrite them to make v1.5 look inevitable; supersede with a new ADR when semantics change.

## Existing groups

- 0001–0015: platform/audio/eval/core boundaries
- 0016–0022: eval identity/evidence hardening
- 0023–0024: Phase2/3 foundation + API/tenant/quota boundary
- 0025–0032: accepted internal-app scope/runtime/data/jobs/access/storage/API/operations

## v1.5 ADR candidates

Implementation should create new ADRs for:

- Domain Harness bounded context
- HarnessVersion/Snapshot immutability
- alias pinning semantics
- typed Rule AST
- FormSpec security boundary
- AudioOperation lifecycle
- Rule governance lifecycle
- Cairn KnowledgeBinding
- dx-service proposal-only authority
- AI Runtime boundary
- Creative primitive / Rule separation

The candidate decisions currently live in
`docs/implementation/v1.5/01_ARCHITECTURE_DECISIONS.md`; they are not accepted ADRs until written/approved here.

When adding an ADR, update this index.
