"""Guard the repository-local Codex harness against documentation drift."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WORKSPACE_SCOPES = (
    "packages/media-core",
    "packages/audio-kernel",
    "packages/audio-harness",
    "packages/audio-providers",
    "packages/audio-production",
    "packages/adapters",
    "verticals/burmese-music",
    "tools/eval-harness",
    "apps/cli",
    "apps/api",
)

REQUIRED_CONTEXT = (
    "AGENTS.md",
    "ARCHITECTURE.md",
    "docs/README.md",
    "docs/CURRENT_STATE.md",
    "docs/product/PRD-v1.6.0.md",
    "docs/implementation/v1.6/STATUS.md",
    "docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md",
)


def test_codex_context_files_exist() -> None:
    missing = [path for path in REQUIRED_CONTEXT if not (ROOT / path).is_file()]
    assert not missing, f"Codex context files missing: {missing}"


def test_every_workspace_distribution_has_scoped_agents() -> None:
    missing = [scope for scope in WORKSPACE_SCOPES if not (ROOT / scope / "AGENTS.md").is_file()]
    assert not missing, f"Workspace scopes missing AGENTS.md: {missing}"


def test_root_agents_is_a_map_not_a_manual() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert len(agents.encode("utf-8")) < 16 * 1024
    for required_link in (
        "ARCHITECTURE.md",
        "docs/product/PRD-v1.6.0.md",
        "docs/implementation/v1.6/STATUS.md",
        "docs/implementation/v1.6/LIBRARY_SUPPORT_MATRIX.md",
    ):
        assert required_link in agents


def test_active_exec_plan_has_required_sections() -> None:
    plan = (ROOT / "docs/exec-plans/active/0001-phase0-real-evals.md").read_text(encoding="utf-8")
    for heading in (
        "## Goal",
        "## Scope",
        "## Non-goals",
        "## Acceptance criteria",
        "## Work breakdown",
        "## Validation",
        "## Human/data blockers",
        "## Decision log",
        "## Results / follow-ups",
    ):
        assert heading in plan


CLAUDE_ENTRYPOINT_MAX_BYTES = 16 * 1024

# P0-01 policy (PRD-v1.5.0 CLOSURE-01): the repository keeps a single thin root
# CLAUDE.md as the unified coding-agent entrypoint. The previous executable
# invariant ("CLAUDE.md must not exist") was outdated: it fought the agreed
# agent-doc structure instead of enforcing it. The contract is now the policy
# itself -- the entrypoint exists, stays thin, and delegates to the canonical
# repository sources (AGENTS.md first) so no Claude-only manual can fork.
CLAUDE_DELEGATION_LINKS = (
    "AGENTS.md",
    "ARCHITECTURE.md",
    "docs/implementation/v1.6/STATUS.md",
)


def test_root_claude_md_is_a_thin_delegate_entrypoint() -> None:
    claude = ROOT / "CLAUDE.md"
    assert claude.is_file(), "root CLAUDE.md must exist as the thin unified coding-agent entrypoint"
    text = claude.read_text(encoding="utf-8")
    assert len(text.encode("utf-8")) < CLAUDE_ENTRYPOINT_MAX_BYTES, (
        "CLAUDE.md must stay a thin entrypoint, not a second architecture manual"
    )
    missing = [link for link in CLAUDE_DELEGATION_LINKS if link not in text]
    assert not missing, f"CLAUDE.md must delegate to canonical sources; missing: {missing}"
    assert text.index("AGENTS.md") < text.index("ARCHITECTURE.md"), (
        "CLAUDE.md reading order must put AGENTS.md first as the canonical entry"
    )
