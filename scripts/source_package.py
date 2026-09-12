"""Build and verify clean source/review packages (P0-01 / PRD-v1.5.0 CLOSURE-04).

Policy: ``docs/development/SOURCE-PACKAGE-POLICY.md``.

Packaging is allowlist-based, never a denylist scrub:

- ``--source head``     ``git archive`` of the committed tree (default). Nothing
                        uncommitted can leak, by construction.
- ``--source worktree`` explicit manifest build over ``git ls-files`` only, for
                        reviewed, explicitly authorized uncommitted changes.
                        Writes ``<output>.manifest.json`` next to the archive.

Either way, the final file list is verified against the forbidden-path gate
before the package is accepted; any hit fails with a non-zero exit code. The
gate is a verification of the allowlist result, not a cleanup mechanism.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_OUTPUT = Path("runtime/source-package/audio-platform-review.zip")

# Directory names forbidden at any depth of a review package.
FORBIDDEN_DIRS_ANYWHERE = frozenset(
    {
        ".git",
        ".venv",
        ".codegraph",
        ".pytest_cache",
        ".ruff_cache",
        "__pycache__",
        "node_modules",
    }
)

# Directory names forbidden only as the leading path segment. ``runtime`` is
# the gitignored root runtime-artifact dir; packages/adapters/src/adapters/
# runtime/ is legitimate tracked source and must stay in the package.
FORBIDDEN_ROOT_DIRS = frozenset({"runtime"})


def forbidden_paths(paths: list[str] | tuple[str, ...] | set[str]) -> list[str]:
    """Return the packaged paths that violate the review-package policy."""
    violations: list[str] = []
    for raw in sorted(paths):
        parts = PurePosixPath(raw.replace("\\", "/")).parts
        if not parts:
            violations.append(raw)
            continue
        name = parts[-1]
        if name == ".env" or name.endswith(".env.local"):
            violations.append(raw)
            continue
        if any(part in FORBIDDEN_DIRS_ANYWHERE for part in parts[:-1]):
            violations.append(raw)
            continue
        if parts[0] in FORBIDDEN_ROOT_DIRS:
            violations.append(raw)
            continue
    return violations


def tracked_worktree_files() -> list[str]:
    """List git-tracked paths (posix style) that exist in the working tree."""
    raw = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout
    paths = (path.replace("\\", "/") for path in raw.decode("utf-8").split("\0"))
    existing = (path for path in paths if path and (ROOT / path).is_file())
    return sorted(existing)


def build_head_archive(output: Path) -> list[str]:
    """Package the committed HEAD tree via git archive."""
    subprocess.run(
        ["git", "archive", "--format=zip", f"--output={output}", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    with zipfile.ZipFile(output) as bundle:
        return bundle.namelist()


def build_worktree_archive(output: Path) -> list[str]:
    """Package tracked working-tree files plus an explicit manifest."""
    included = tracked_worktree_files()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as bundle:
        for relative in included:
            bundle.write(ROOT / relative, relative)
    manifest = output.with_suffix(output.suffix + ".manifest.json")
    manifest.write_text(
        json.dumps({"source": "worktree", "files": included}, indent=2) + "\n",
        encoding="utf-8",
    )
    return included


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"archive destination (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--source",
        choices=("head", "worktree"),
        default="head",
        help="package the committed HEAD tree or tracked working-tree files",
    )
    args = parser.parse_args(argv)

    output = args.output if args.output.is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)

    build = build_head_archive if args.source == "head" else build_worktree_archive
    names = build(output)

    violations = forbidden_paths(names)
    if violations:
        print("review package rejected; forbidden paths found:", file=sys.stderr)
        for path in violations:
            print(f"  {path}", file=sys.stderr)
        return 2

    print(f"{args.source} review package: {output} ({len(names)} files, 0 forbidden paths)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
