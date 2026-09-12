#!/usr/bin/env bash
set -euo pipefail

uv run ruff check .
uv run ruff format --check .
uv run pyright packages verticals tools apps

# OpenAPI contract drift gates:
#  - the ops-api OpenAPI snapshot must describe the running application
#  - the ops-web generated client must describe the committed snapshot
uv run python scripts/check_ops_openapi.py
api_client_tmp="$(mktemp -d)"
trap 'rm -rf "$api_client_tmp"' EXIT
API_CLIENT_OUT_DIR="$api_client_tmp" node apps/ops-web/scripts/generate-api-client.mjs
for artifact in "src/api/generated.ts" "src/api/operations.ts"; do
  if ! diff -q "$api_client_tmp/$artifact" "apps/ops-web/$artifact" >/dev/null; then
    echo "error: apps/ops-web/$artifact is stale; run pnpm api:regenerate in apps/ops-web" >&2
    exit 1
  fi
done

uv run pytest tests/test_boundary.py tests/test_vocabulary.py -q
uv run pytest -q
