"""Durable job entry points.

Task modules accept a durable job ID and resolve all business state through
the application service.  They intentionally expose no provider or storage
SDK objects across worker boundaries.
"""

from .analysis import run_analysis
from .generation import run_generation

__all__ = ["run_analysis", "run_generation"]
