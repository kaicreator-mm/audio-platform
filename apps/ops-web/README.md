# Internal Operations Console

React/Vite intranet client using the generated Ops API contract.

Current console is module-first. v1.5 adds structured FormSpec, Harness Workbench, Goal-first Production Workbench
and Rule-first Review without removing operational/system views.

```bash
pnpm install --frozen-lockfile
pnpm test:run
pnpm build
```

Security invariants:

- bearer token in memory only;
- no storage credentials;
- no executable UI content from LLM/FormSpec;
- server-authoritative validation.
