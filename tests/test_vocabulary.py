"""Second line of defence: no domain vocabulary baked into platform code.

Kept as a blacklist, but no longer load-bearing -- the primary check is the
dependency graph. This exists to catch a music word being typed into core,
which the open QualifiedName vocabulary should make unnecessary anyway.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLATFORM = [
    ROOT / "packages/media-core/src/media_core",
    ROOT / "packages/audio-kernel/src/audio_kernel",
]

FORBIDDEN = [
    "song",
    "lyric",
    "chorus",
    "verse",
    "melody",
    "singer",
    "vocalist",
    "arrangement",
    "catalog",
    "bpm",
    "harmony",
    "notes",
    "performance_import",
    "diagnosis",
    "suggestion",
]
SPECULATIVE = ["dialogue", "timecode", "smpte", "lipsync", "subtitle", "screenplay"]

_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _docstrings(tree: ast.AST) -> set[int]:
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, _OWNERS) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                out.add(id(first.value))
    return out


def _surface(path: Path) -> str:
    tree = ast.parse(path.read_text())
    skip = _docstrings(tree)
    words: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            words.append(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            words.append(node.name)
        elif isinstance(node, ast.arg):
            words.append(node.arg)
        elif isinstance(node, ast.Attribute):
            words.append(node.attr)
        elif (
            isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip
        ):
            words.append(node.value)
    return "\n".join(words).lower()


@pytest.mark.parametrize("d", PLATFORM, ids=lambda p: p.name)
@pytest.mark.parametrize("words,label", [(FORBIDDEN, "domain"), (SPECULATIVE, "speculative")])
def test_platform_surface_is_domain_free(d: Path, words: list[str], label: str) -> None:
    offenders = [
        f"{p.relative_to(ROOT)}: {w!r}"
        for p in d.rglob("*.py")
        for w in words
        if re.search(rf"\b{w}", _surface(p))
    ]
    assert not offenders, (
        f"{label} vocabulary in the platform:\n  "
        + "\n  ".join(offenders)
        + "\n\nMove the module to a vertical rather than renaming it into a fake "
        "generic abstraction."
    )
