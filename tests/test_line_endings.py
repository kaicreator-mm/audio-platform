"""Line-ending policy sanity (P0-01 / PRD-v1.5.0 CLOSURE-05).

Windows CRLF drift once disguised itself as a mass of "modified" files and
poisoned release/audit diffs. The policy (``.gitattributes`` +
``docs/development/LINE-ENDINGS.md``) is: repository truth is LF, index blobs
are LF-normalized, and a working-tree change that carries no content change is
a policy violation, not progress.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_gitattributes_pins_the_normalization_policy() -> None:
    text = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in text, "all text files must normalize to LF"
    assert "*.sh text eol=lf" in text, "shell scripts must stay LF even if the global rule moves"
    assert "-text" in text, "known binary suffixes must be excluded from normalization"


def test_index_blobs_are_lf_normalized() -> None:
    out = subprocess.run(
        ["git", "ls-files", "--eol"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout
    offenders: list[str] = []
    for line in out.splitlines():
        attrs, _, path = line.partition("\t")
        fields = attrs.split()
        if not fields or not fields[0].startswith("i/"):
            continue
        index_eol = fields[0].removeprefix("i/")
        if index_eol in {"", "none"}:  # binary or submodule entries
            continue
        if index_eol != "lf":
            offenders.append(f"{fields[0]}: {path}")
    assert not offenders, f"index blobs must be LF-normalized, found: {offenders}"


def test_working_tree_changes_are_not_eol_only_noise() -> None:
    def changed(*options: str) -> set[str]:
        out = subprocess.run(
            ["git", "diff", *options, "--name-only", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        ).stdout
        return set(out.splitlines())

    apparent = changed()
    semantic = changed("--ignore-space-at-eol")
    phantom = apparent - semantic
    assert not phantom, (
        "eol-only phantom diffs are forbidden (review with "
        f"`git diff --ignore-space-at-eol`): {sorted(phantom)}"
    )
