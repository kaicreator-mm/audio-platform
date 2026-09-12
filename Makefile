.PHONY: sync test lint fmt types arch status preflight source-package check ci

sync:  ; uv sync --locked
test:  ; uv run pytest -q
lint:  ; uv run ruff check .
fmt:   ; uv run ruff format .
types: ; uv run pyright packages verticals tools apps
arch:  ; uv run pytest tests/test_boundary.py tests/test_vocabulary.py -q
status:; uv run apx status
preflight:; ./scripts/codex-preflight.sh
infra-smoke:; uv run python scripts/internal_app_infra_smoke.py

# Clean source/review package (allowlist + forbidden-path gate, CLOSURE-04).
source-package:; uv run python scripts/source_package.py

# Local full verification.
check:; ./scripts/codex-check.sh

# Same verification surface as CI, after a locked sync.
ci: sync
	./scripts/codex-check.sh
	@echo "--- unbound profiles (ADR-0006) ---"
	@uv run python -c "from burmese_music.profiles import unresolved_profiles; print(unresolved_profiles())"
