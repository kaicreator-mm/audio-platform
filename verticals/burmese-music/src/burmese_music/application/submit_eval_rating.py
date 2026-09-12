"""Human rating command; remains fail-closed until the evidence gate opens."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class SubmitEvalRating:
    rater_id: str
    run_id: str
    item_id: str
    metric_id: str
    value: Any

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.submit_rating(
                self.run_id,
                self.item_id,
                self.metric_id,
                self.value,
                self.rater_id,
            )
        )


def submit_eval_rating(service: LibraryService, **values: Any) -> dict[str, Any]:
    return SubmitEvalRating(**values).execute(service)


__all__ = ["SubmitEvalRating", "submit_eval_rating"]
