"""media-core: media-generic domain primitives.

BOUNDARY (ADR-0001): nothing here may name a domain concept. Not by blacklist --
by construction: operation, activity and artifact types are open QualifiedNames
declared by verticals, and core makes no judgement about whether a measurement
is good enough for anyone's diagnosis.

Enforced by tests/test_boundary.py (dependency direction) and
tests/test_vocabulary.py.
"""

from .artifacts import ArtifactBlob, ArtifactStore, VersionArtifact
from .assets import Asset, UnknownRole, VersionAsset, register_role, registered_roles
from .canonical_data import (
    NotCanonicalData,
    assert_canonical_data,
    canonical_json_bytes,
    content_hash,
)
from .evidence import (
    EVIDENCE_SCHEMA,
    Evidence,
    EvidenceRequirement,
    MissingEvidence,
    require_evidence,
)
from .freezing import EMPTY, FrozenMapping, NotFreezable, freeze, freeze_fields
from .graph import CycleDetected, LineageGraph
from .measurement import Measurement, Validity
from .names import (
    InvalidQualifiedName,
    UnregisteredName,
    declare,
    qualified,
    registered,
    require_registered,
)
from .operations import Activity, OperationInput, TransformOperation
from .provenance import ExecutionProvenance, Reproducibility, ReproducibilityRecord
from .references import durable_reference
from .timeline import CANONICAL_SAMPLE_RATE, RateMismatch, SampleRange
from .versions import (
    LifecycleState,
    TrackVersion,
    UserVersionPreference,
    VersionLifecycle,
)

__all__ = [
    "canonical_json_bytes",
    "content_hash",
    "assert_canonical_data",
    "NotCanonicalData",
    "Evidence",
    "EvidenceRequirement",
    "EVIDENCE_SCHEMA",
    "MissingEvidence",
    "require_evidence",
    "durable_reference",
    "freeze",
    "freeze_fields",
    "FrozenMapping",
    "NotFreezable",
    "EMPTY",
    "CANONICAL_SAMPLE_RATE",
    "SampleRange",
    "RateMismatch",
    "qualified",
    "declare",
    "require_registered",
    "registered",
    "InvalidQualifiedName",
    "UnregisteredName",
    "Measurement",
    "Validity",
    "Asset",
    "VersionAsset",
    "UnknownRole",
    "register_role",
    "registered_roles",
    "TrackVersion",
    "VersionLifecycle",
    "UserVersionPreference",
    "LifecycleState",
    "TransformOperation",
    "OperationInput",
    "Activity",
    "LineageGraph",
    "CycleDetected",
    "ReproducibilityRecord",
    "Reproducibility",
    "ExecutionProvenance",
    "ArtifactBlob",
    "VersionArtifact",
    "ArtifactStore",
]
