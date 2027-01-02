"""Expose the generated MixStudio ports Python package to pytest."""

from __future__ import annotations

import sys
from pathlib import Path

PORTS_PYTHON_SRC = Path(__file__).resolve().parents[3] / "packages" / "ports" / "python" / "src"
if str(PORTS_PYTHON_SRC) not in sys.path:
    sys.path.insert(0, str(PORTS_PYTHON_SRC))
