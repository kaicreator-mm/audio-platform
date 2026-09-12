#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="runtime/v1.6-local-evidence/$STAMP"
mkdir -p "$OUT"

run() {
  local name="$1"; shift
  echo "> $*" | tee "$OUT/$name.log"
  set +e
  "$@" >>"$OUT/$name.log" 2>&1
  local rc=$?
  set -e
  printf '%s\n' "$rc" > "$OUT/$name.exit"
  return 0
}

{
  echo "date=$(date -Iseconds)"
  echo "head=$(git rev-parse HEAD 2>/dev/null || echo no-git)"
  echo "python=$(python --version 2>&1)"
  echo "uv=$(uv --version 2>&1 || true)"
  echo "node=$(node --version 2>&1 || true)"
  echo "pnpm=$(pnpm --version 2>&1 || true)"
  echo "ffmpeg=$(ffmpeg -version 2>/dev/null | head -1 || true)"
} > "$OUT/environment.txt"

git status --short > "$OUT/git-status.txt" 2>&1 || true
git log --oneline -100 > "$OUT/git-log.txt" 2>&1 || true

run uv-lock uv lock --check
run uv-sync uv sync --locked --group dev
run ruff-check uv run ruff check .
run ruff-format uv run ruff format --check .
run pyright uv run pyright packages verticals tools apps
run pytest uv run pytest -q
run alembic-current env AUDIO_PLATFORM_DATABASE_URL="sqlite:///$ROOT/runtime/v16-evidence.sqlite3" python -m alembic -c alembic.ini upgrade head

if command -v pnpm >/dev/null 2>&1; then
  run pnpm-install pnpm --dir apps/ops-web install --frozen-lockfile
  run frontend-test pnpm --dir apps/ops-web test:run
  run frontend-build pnpm --dir apps/ops-web build
fi

python - <<PY > "$OUT/provider-report.json" || true
import json, sys
for p in ["packages/media-core/src","packages/audio-kernel/src","packages/audio-harness/src","packages/audio-providers/src","packages/audio-production/src"]:
    sys.path.insert(0,p)
from audio_providers import capability_report
print(json.dumps(capability_report(), indent=2, ensure_ascii=False))
PY

ARCHIVE="runtime/audio-platform-v1.6-local-evidence-$STAMP.tar.gz"
tar -czf "$ARCHIVE" -C "$(dirname "$OUT")" "$(basename "$OUT")"
echo "$ARCHIVE"
