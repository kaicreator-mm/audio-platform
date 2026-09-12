"""Persistence record shapes shared by repository adapters.

These are deliberately plain frozen records rather than ORM entities. The
SQLAlchemy Core table definitions remain owned by the repository while these
models make the accepted column vocabulary importable to commands and tests.
"""

from .artifacts import AnalysisArtifact
from .assets import Asset, VersionAsset
from .audit import AuditEvent
from .evals import EvalObjective, EvalRun
from .jobs import Job
from .operators import Operator
from .performance_orders import PerformanceOrder
from .performer_tasks import PerformerTask
from .qc import QcResult
from .ratings import EvalRating
from .songs import Song
from .transform_operations import Activity, OperationInput, TransformOperation
from .upload_sessions import UploadSession
from .versions import TrackVersion, VersionLifecycle

__all__ = [
    "Activity",
    "AnalysisArtifact",
    "Asset",
    "AuditEvent",
    "EvalObjective",
    "EvalRating",
    "EvalRun",
    "Job",
    "OperationInput",
    "Operator",
    "PerformerTask",
    "PerformanceOrder",
    "QcResult",
    "Song",
    "TrackVersion",
    "TransformOperation",
    "UploadSession",
    "VersionAsset",
    "VersionLifecycle",
]
