from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class TransformOperation:
    id: str
    type: str
    output_version_id: str
    input_version_ids_by_role: dict[str, str] = field(default_factory=dict)
    parameters: dict[str, object] = field(default_factory=dict)
    execution_record_id: str | None = None
    created_at: str = ""

    __tablename__ = "transform_operations"


@dataclass(frozen=True, slots=True)
class OperationInput:
    operation_id: str
    role: str
    version_id: str

    __tablename__ = "operation_inputs"


@dataclass(frozen=True, slots=True)
class Activity:
    id: str
    song_id: str
    kind: str
    operation_id: str | None = None
    actor_id: str | None = None
    details: dict[str, object] = field(default_factory=dict)
    occurred_at: str = ""

    __tablename__ = "activities"
