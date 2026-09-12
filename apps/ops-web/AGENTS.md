# Internal operations console instructions

Scope: `apps/ops-web/**`.

Current UI is module-first; v1.5 intentionally adds goal-first production flows.

Rules:
- bearer token remains React-memory-only;
- use the generated OpenAPI contract;
- FormSpec renders only allowlisted components;
- never execute HTML/JS from LLM-generated form content;
- server is the authoritative validator;
- show human decision, reason, risk, validation, before/after and alternatives;
- natural-language chat is supplementary, not the only interaction model;
- keep operator/system pages even when production workbench becomes the main domain flow.
