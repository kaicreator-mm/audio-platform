# Claude Code usage

Root `CLAUDE.md` is intentionally a thin entrypoint and must delegate to the same
`AGENTS.md` / architecture / task sources used by other Coding Agents.

Do not maintain a second Claude-only architecture manual.

Resolved by P0-01: the old assertion that root `CLAUDE.md` must be absent was replaced in
`tests/test_codex_harness.py` by `test_root_claude_md_is_a_thin_delegate_entrypoint`,
which enforces the agreed policy (exists, stays thin, delegates to `AGENTS.md` first).
