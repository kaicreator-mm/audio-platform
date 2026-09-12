"""LLM adapter.

Called ONLY from the orchestration and vertical layers. The kernel does not know
an LLM exists, so measurement keeps working when the LLM does not.

The LLM never computes numbers and never judges whether something sounds good.
It phrases differences and proposes edits; the user adjudicates by ear.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class PhrasingRequest:
    """Findings are computed structurally; the LLM only supplies wording.

    Templates are human-reviewed because model fluency in Burmese trails its
    fluency in English -- grammatical output can still read wooden.
    """

    template_key: str
    slots: dict[str, Any]
    language: str = "my"
    definitive: bool = False  # False when the underlying measurement is advisory


class LLMProvider(Protocol):
    def phrase(self, request: PhrasingRequest) -> str: ...
