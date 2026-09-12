"""Operations and activities.

TransformOperation produces exactly one new Version. Activity produces
something that is not a version.

SINGLE-OUTPUT INVARIANT: when a provider returns three candidates from one
request, that is three operations sharing one ExecutionRecord -- never one
operation with three outputs.

`type` is a QualifiedName, not an enum. Core does not know what a mix is.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .freezing import FrozenMapping, freeze_fields
from .names import qualified


@dataclass(frozen=True, slots=True)
class OperationInput:
    """One labelled edge into an operation. Multi-parent merge lives here."""

    version_id: str
    role: str


@dataclass(frozen=True, slots=True)
class TransformOperation:
    id: str
    type: str
    inputs: tuple[OperationInput, ...]
    output_version_id: str
    execution_record_id: str | None = None
    parameters: FrozenMapping | dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        qualified(self.type)
        roles = [i.role for i in self.inputs]
        if len(roles) != len(set(roles)):
            raise ValueError(f"duplicate input roles in operation {self.id}: {roles}")
        freeze_fields(self, "parameters")

    @property
    def input_version_ids(self) -> tuple[str, ...]:
        return tuple(i.version_id for i in self.inputs)


@dataclass(frozen=True, slots=True)
class Activity:
    """Produces no version."""

    id: str
    type: str
    subject_ref: str
    output_ref: str | None = None
    execution_record_id: str | None = None

    def __post_init__(self) -> None:
        qualified(self.type)
