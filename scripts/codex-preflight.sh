#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' '== Codex preflight =='
printf 'repo: '; pwd
printf 'uv:   '; uv --version

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  printf '%s\n' '-- git status --'
  git status --short
else
  printf '%s\n' 'warning: not inside a Git worktree; Codex works best after importing this scaffold into Git.'
fi

uv lock --check
uv sync --locked
uv run python -c 'import sys; print("python:", sys.version.split()[0])'
printf '%s\n' '-- project status --'
uv run apx status
printf '%s\n' '-- phase-0 specs --'
uv run apx specs
