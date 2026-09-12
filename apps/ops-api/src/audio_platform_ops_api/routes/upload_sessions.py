"""Compatibility import for the upload-session transport surface.

The endpoints remain owned by ``routes.assets`` so the router registry has a
single source of truth and OpenAPI operation IDs stay stable.  This module is
an intentional named seam for callers and generated tooling that address the
upload aggregate directly.
"""

from .assets import create_upload_session, router, write_upload, write_upload_part

__all__ = ["create_upload_session", "router", "write_upload", "write_upload_part"]
