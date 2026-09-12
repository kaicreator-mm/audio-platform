from pathlib import Path


def test_infra_smoke_make_target_is_read_only_runner() -> None:
    makefile = (Path(__file__).resolve().parents[2] / "Makefile").read_text(encoding="utf-8")
    assert "infra-smoke:; uv run python scripts/internal_app_infra_smoke.py" in makefile
    target = makefile.split("infra-smoke:;", 1)[1].splitlines()[0]
    assert not any(token in target for token in (" up", " down", " restart", " rm", " prune"))
