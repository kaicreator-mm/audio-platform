from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EvalRating:
    id: str
    run_id: str
    item_id: str
    metric_id: str
    rater_id: str
    value: object
    created_at: str = ""

    __tablename__ = "eval_ratings"
