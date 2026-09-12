"""Optional-stack stub: pedalboard is deliberately not installed (see AGENTS.md).

pyright resolves this module through stubPath so optional adapter imports
type-check as Any in the locked dev environment; runtime imports remain
lazy/guarded and fail closed when the package is absent.
"""

from typing import Any

def __getattr__(name: str) -> Any: ...
