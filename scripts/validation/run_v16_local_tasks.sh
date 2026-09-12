#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="${1:-$(pwd)}"
cd "$ROOT"
STAMP="${RUN_ID:-$(date +%Y%m%d-%H%M%S)}"
OUT="runtime/v1.6-local-evidence/$STAMP"
mkdir -p "$OUT"
echo "$OUT" > "$OUT/EVIDENCE_ROOT.txt"

run_gate() {
  local id="$1"; shift
  local name="$1"; shift
  local log="$OUT/${id}.${name}.log"
  echo "> $*" | tee "$log"
  set +e
  "$@" >>"$log" 2>&1
  rc=$?
  set -e
  echo "$rc" > "$OUT/${id}.${name}.exit"
  return 0
}

python --version > "$OUT/python-version.txt" 2>&1 || true
uv --version > "$OUT/uv-version.txt" 2>&1 || true
node --version > "$OUT/node-version.txt" 2>&1 || true
pnpm --version > "$OUT/pnpm-version.txt" 2>&1 || true
ffmpeg -version > "$OUT/ffmpeg-version.txt" 2>&1 || true
git rev-parse HEAD > "$OUT/git-head.txt" 2>&1 || true
git status --short > "$OUT/git-status.txt" 2>&1 || true

run_gate LOCAL-01 uv-lock uv lock --check
run_gate LOCAL-01 uv-sync uv sync --locked --group dev
run_gate LOCAL-01 ruff uv run ruff check .
run_gate LOCAL-01 ruff-format uv run ruff format --check .
run_gate LOCAL-01 pyright uv run pyright packages verticals tools apps
run_gate LOCAL-01 pytest uv run pytest -q

if command -v pnpm >/dev/null 2>&1; then
  run_gate LOCAL-02 install pnpm --dir apps/ops-web install --frozen-lockfile
  run_gate LOCAL-02 tests pnpm --dir apps/ops-web test:run
  run_gate LOCAL-02 build pnpm --dir apps/ops-web build
  run_gate LOCAL-02 api-check pnpm --dir apps/ops-web api:check
fi

SQLITE_DB="$ROOT/runtime/v16-local-$STAMP.sqlite3"
run_gate LOCAL-03 migrate env AUDIO_PLATFORM_DATABASE_URL="sqlite:///$SQLITE_DB" python -m alembic -c alembic.ini upgrade head
run_gate LOCAL-03 sqlite-tests uv run pytest -q \
  tests/internal_app/test_job_dispatcher.py \
  tests/internal_app/test_worker_reconciliation.py \
  tests/test_harness_persistence_sqlite.py \
  tests/test_v16_baseline.py

python - <<'PY' > "$OUT/provider-report.json" 2>"$OUT/provider-report.err" || true
import json
from audio_providers import capability_report
print(json.dumps(capability_report(), indent=2, ensure_ascii=False))
PY

cat <<EOF
Local baseline gates collected in:
$OUT

Continue optional/model/manual tasks from the task markdown files.
Do NOT run Hidden Validation until LOCAL-16 is closed.
EOF
