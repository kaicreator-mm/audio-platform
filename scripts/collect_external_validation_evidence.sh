#!/usr/bin/env bash
set -Eeuo pipefail

# Collect full local release-validation + Git-history evidence for review.
#
# Run from the repository root in the user's real Git worktree:
#   chmod +x scripts/collect_external_validation_evidence.sh
#   ./scripts/collect_external_validation_evidence.sh
#
# Optional: provide existing services instead of disposable Docker containers:
#   AUDIO_PLATFORM_TEST_DATABASE_URL='postgresql+psycopg://...' \
#   AUDIO_PLATFORM_P003_TEST_DATABASE_URL='postgresql+psycopg://...' \
#   AUDIO_PLATFORM_TEST_REDIS_URL='redis://...' \
#   ./scripts/collect_external_validation_evidence.sh
#
# The script does NOT commit, reset, clean, or modify tracked source files.
# It may create/update ignored .venv/node_modules/runtime build artifacts.

ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
if [[ -z "$ROOT" ]]; then
  echo "ERROR: run this script inside the real Git worktree; .git history is required." >&2
  exit 2
fi
cd "$ROOT"

STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_ROOT="$ROOT/runtime/external-validation-evidence"
OUT="$OUT_ROOT/$STAMP"
mkdir -p "$OUT/logs" "$OUT/git"
SUMMARY="$OUT/summary.tsv"
printf 'step\texit_code\n' > "$SUMMARY"

PG_CONTAINER=""
REDIS_CONTAINER=""

cleanup() {
  set +e
  [[ -n "$REDIS_CONTAINER" ]] && docker rm -f "$REDIS_CONTAINER" >/dev/null 2>&1 || true
  [[ -n "$PG_CONTAINER" ]] && docker rm -f "$PG_CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup EXIT

run_step() {
  local name="$1"; shift
  local log="$OUT/logs/${name}.log"
  echo "== $name =="
  set +e
  "$@" > >(tee "$log") 2>&1
  local rc=${PIPESTATUS[0]}
  set -e
  printf '%s\t%s\n' "$name" "$rc" >> "$SUMMARY"
  return 0
}

record_cmd() {
  local name="$1"; shift
  { echo '$' "$@"; "$@"; } > "$OUT/git/${name}.txt" 2>&1 || true
}

free_port() {
  python - <<'PY'
import socket
s=socket.socket(); s.bind(('127.0.0.1',0)); print(s.getsockname()[1]); s.close()
PY
}

wait_postgres() {
  local c="$1"
  for _ in $(seq 1 60); do
    if docker exec "$c" pg_isready -U postgres -d audio_validation >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  return 1
}

wait_redis() {
  local c="$1"
  for _ in $(seq 1 60); do
    if docker exec "$c" redis-cli ping 2>/dev/null | grep -q PONG; then return 0; fi
    sleep 1
  done
  return 1
}

# ---------------------------------------------------------------------------
# 1. Environment and Git evidence. This is the part the uploaded source archive
# cannot provide because review packages intentionally exclude .git.
# ---------------------------------------------------------------------------
{
  echo "observed_at=$(date -Iseconds)"
  echo "repo=$ROOT"
  echo "head=$(git rev-parse HEAD)"
  echo "branch=$(git branch --show-current || true)"
  echo "python=$(python --version 2>&1 || true)"
  echo "uv=$(uv --version 2>&1 || true)"
  echo "node=$(node --version 2>&1 || true)"
  echo "pnpm=$(pnpm --version 2>&1 || true)"
  echo "docker=$(docker --version 2>&1 || true)"
} > "$OUT/environment.txt"

record_cmd git-status git status --short --branch
record_cmd git-log git log --date=iso-strict --decorate --stat -n 200
record_cmd git-log-oneline git log --date=iso-strict --decorate --oneline -n 300
record_cmd git-docs-history git log --date=iso-strict --name-status -- README.md AGENTS.md ARCHITECTURE.md CLAUDE.md docs adr
record_cmd git-deleted-docs git log --all --date=iso-strict --diff-filter=D --name-status -- docs README.md AGENTS.md ARCHITECTURE.md CLAUDE.md
record_cmd git-ls-files git ls-files
record_cmd git-diff git diff --no-ext-diff -- README.md AGENTS.md ARCHITECTURE.md CLAUDE.md docs tests scripts
record_cmd git-diff-cached git diff --cached --no-ext-diff -- README.md AGENTS.md ARCHITECTURE.md CLAUDE.md docs tests scripts

# Last commit touching every current tracked documentation/control file.
python - <<'PY' > "$OUT/git/doc-last-change.tsv"
import subprocess
from pathlib import Path
root=Path.cwd()
paths=subprocess.check_output(['git','ls-files','-z','README.md','AGENTS.md','ARCHITECTURE.md','CLAUDE.md','docs','adr'], cwd=root).decode().split('\0')
print('path\tcommit\tdate\tsubject')
for p in sorted(x for x in paths if x):
    cp=subprocess.run(['git','log','-1','--format=%H%x09%aI%x09%s','--',p], cwd=root, text=True, capture_output=True)
    line=cp.stdout.strip().replace('\n',' ')
    print(f'{p}\t{line}')
PY

# ---------------------------------------------------------------------------
# 2. Locked dependencies.
# ---------------------------------------------------------------------------
run_step uv_lock_check uv lock --check
run_step uv_sync uv sync --locked

if command -v pnpm >/dev/null 2>&1; then
  run_step pnpm_install pnpm --dir apps/ops-web install --frozen-lockfile
else
  echo "pnpm not found" > "$OUT/logs/pnpm_install.log"
  printf 'pnpm_install\t127\n' >> "$SUMMARY"
fi

# Python Playwright browser used by scripts/internal_app_release_gate.py.
if command -v uv >/dev/null 2>&1; then
  run_step playwright_install uv run playwright install chromium
fi

# ---------------------------------------------------------------------------
# 3. Real PostgreSQL + Redis evidence.
# Use explicitly supplied URLs if present; otherwise create disposable Docker
# services. SQLite is deliberately NOT substituted for PostgreSQL-only gates.
# ---------------------------------------------------------------------------
PG_URL="${AUDIO_PLATFORM_TEST_DATABASE_URL:-}"
P003_URL="${AUDIO_PLATFORM_P003_TEST_DATABASE_URL:-}"
REDIS_URL="${AUDIO_PLATFORM_TEST_REDIS_URL:-}"

if [[ -z "$PG_URL" || -z "$P003_URL" ]]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: PostgreSQL URL not supplied and docker is unavailable." | tee "$OUT/logs/postgres_setup.log"
    printf 'postgres_setup\t127\n' >> "$SUMMARY"
  else
    PG_PORT="$(free_port)"
    PG_CONTAINER="audio-platform-verify-pg-${STAMP//[^0-9]/}"
    run_step postgres_start docker run -d --rm \
      --name "$PG_CONTAINER" \
      -e POSTGRES_USER=postgres \
      -e POSTGRES_PASSWORD=postgres \
      -e POSTGRES_DB=audio_validation \
      -p "127.0.0.1:${PG_PORT}:5432" \
      postgres:16-alpine
    if wait_postgres "$PG_CONTAINER"; then
      PG_URL="postgresql+psycopg://postgres:postgres@127.0.0.1:${PG_PORT}/audio_validation"
      P003_URL="$PG_URL"
      printf 'postgres_ready\t0\n' >> "$SUMMARY"
    else
      echo "PostgreSQL did not become ready" | tee "$OUT/logs/postgres_ready.log"
      printf 'postgres_ready\t1\n' >> "$SUMMARY"
    fi
  fi
fi

if [[ -z "$REDIS_URL" ]]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: Redis URL not supplied and docker is unavailable." | tee "$OUT/logs/redis_setup.log"
    printf 'redis_setup\t127\n' >> "$SUMMARY"
  else
    REDIS_PORT="$(free_port)"
    REDIS_CONTAINER="audio-platform-verify-redis-${STAMP//[^0-9]/}"
    run_step redis_start docker run -d --rm \
      --name "$REDIS_CONTAINER" \
      -p "127.0.0.1:${REDIS_PORT}:6379" \
      redis:7-alpine
    if wait_redis "$REDIS_CONTAINER"; then
      REDIS_URL="redis://127.0.0.1:${REDIS_PORT}/0"
      printf 'redis_ready\t0\n' >> "$SUMMARY"
    else
      echo "Redis did not become ready" | tee "$OUT/logs/redis_ready.log"
      printf 'redis_ready\t1\n' >> "$SUMMARY"
    fi
  fi
fi

# Do not write user-supplied credentials into the evidence pack.
{
  echo "postgres_configured=$([[ -n "$PG_URL" ]] && echo yes || echo no)"
  echo "harness_postgres_configured=$([[ -n "$P003_URL" ]] && echo yes || echo no)"
  echo "redis_configured=$([[ -n "$REDIS_URL" ]] && echo yes || echo no)"
  echo "sqlite_release_gate=yes"
} > "$OUT/service-configuration.txt"

export AUDIO_PLATFORM_TEST_DATABASE_URL="$PG_URL"
export AUDIO_PLATFORM_P003_TEST_DATABASE_URL="$P003_URL"
export AUDIO_PLATFORM_TEST_REDIS_URL="$REDIS_URL"

# ---------------------------------------------------------------------------
# 4. Code/static/contract/full tests.
# ---------------------------------------------------------------------------
run_step preflight ./scripts/codex-preflight.sh
run_step ruff_check uv run ruff check .
run_step ruff_format_check uv run ruff format --check .
run_step pyright uv run pyright packages verticals tools apps
run_step openapi_contract uv run python scripts/check_ops_openapi.py
run_step architecture_tests uv run pytest tests/test_boundary.py tests/test_vocabulary.py -q
run_step source_package_tests uv run pytest tests/test_source_package.py tests/test_line_endings.py -q

# Explicit DB-specific evidence; -rs exposes accidental skips.
if [[ -n "$PG_URL" && -n "$P003_URL" ]]; then
  run_step postgres_integration uv run pytest \
    tests/internal_app/test_postgresql_integration.py \
    tests/test_harness_persistence_postgres.py -q -rs
fi

# Full suite with PG + Redis env exported, so configured opt-in tests do not hide behind skips.
run_step pytest_full uv run pytest -q -rs

# ---------------------------------------------------------------------------
# 5. Frontend + browser. The browser release gate intentionally uses its
# repository-owned SQLite profile; this exercises the UI/API workflow without
# pretending SQLite proves PostgreSQL behavior.
# ---------------------------------------------------------------------------
if command -v pnpm >/dev/null 2>&1; then
  run_step frontend_tests pnpm --dir apps/ops-web test:run
  run_step frontend_build pnpm --dir apps/ops-web build
else
  printf 'frontend_tests\t127\nfrontend_build\t127\n' >> "$SUMMARY"
fi

if [[ -d apps/ops-web/dist ]]; then
  run_step sqlite_browser_release_gate uv run python scripts/internal_app_release_gate.py \
    --web-dist-dir apps/ops-web/dist --json
else
  echo "apps/ops-web/dist missing; frontend build did not produce a bundle" > "$OUT/logs/sqlite_browser_release_gate.log"
  printf 'sqlite_browser_release_gate\t127\n' >> "$SUMMARY"
fi

# Keep a dependency snapshot for reproducibility.
run_step uv_freeze uv pip freeze
if command -v pnpm >/dev/null 2>&1; then
  run_step pnpm_list pnpm --dir apps/ops-web list --depth 0
fi

# ---------------------------------------------------------------------------
# 6. Evidence bundle. Prefer 7z, fall back to tar.gz.
# ---------------------------------------------------------------------------
cat > "$OUT/README.txt" <<EOF2
Audio Platform external validation evidence
Observed: $(date -Iseconds)
HEAD: $(git rev-parse HEAD)

This pack intentionally contains:
- Git history/status needed for documentation cleanup decisions
- locked dependency setup logs
- real PostgreSQL and Redis integration results when configured
- full pytest/static/OpenAPI results
- frontend Vitest/build results
- Playwright browser release gate using the repository-owned SQLite profile

It intentionally does not contain environment secrets.
See summary.tsv for per-step exit codes.
EOF2

ARCHIVE_BASE="$OUT_ROOT/audio-platform-external-validation-${STAMP}"
if command -v 7zz >/dev/null 2>&1; then
  (cd "$OUT_ROOT" && 7zz a -t7z -mx=9 -ms=on "${ARCHIVE_BASE}.7z" "$STAMP" >/dev/null)
  ARCHIVE="${ARCHIVE_BASE}.7z"
elif command -v 7z >/dev/null 2>&1; then
  (cd "$OUT_ROOT" && 7z a -t7z -mx=9 -ms=on "${ARCHIVE_BASE}.7z" "$STAMP" >/dev/null)
  ARCHIVE="${ARCHIVE_BASE}.7z"
else
  tar -C "$OUT_ROOT" -czf "${ARCHIVE_BASE}.tar.gz" "$STAMP"
  ARCHIVE="${ARCHIVE_BASE}.tar.gz"
fi

if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "$ARCHIVE" | tee "${ARCHIVE}.sha256"
fi

echo
echo "Evidence directory: $OUT"
echo "Upload this file to ChatGPT: $ARCHIVE"
echo "Summary: $SUMMARY"
