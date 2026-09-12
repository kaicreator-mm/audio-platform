"""Upload/ingestion use cases carved out of LibraryService.

Each handler owns one cohesive command (create session, upload part, complete
provider multipart + import).  The compatibility facade (``LibraryService``)
delegates to these handlers while old callers migrate.
"""

from __future__ import annotations

from .complete_import import import_upload
from .create_session import create_upload_session
from .upload_parts import (
    write_upload,
    write_upload_part,
    write_upload_part_stream,
    write_upload_stream,
)

__all__ = [
    "create_upload_session",
    "import_upload",
    "write_upload",
    "write_upload_part",
    "write_upload_part_stream",
    "write_upload_stream",
]
