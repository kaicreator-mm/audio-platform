"""Coded fail-closed worker failures."""

from __future__ import annotations


class WorkerError(Exception):
    """A deterministic failure that maps onto the worker protocol error response."""

    def __init__(self, code: str, message: str = "", *, exit_code: int = 2) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.exit_code = exit_code
