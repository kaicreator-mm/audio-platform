"""Router registry for the accepted non-human-gated internal API."""

from fastapi import APIRouter

from .activities import router as activities_router
from .analysis import router as analysis_router
from .assets import router as assets_router
from .benchmarks import router as benchmarks_router
from .diagnosis import router as diagnosis_router
from .eval_runs import router as eval_runs_router
from .evidence import router as evidence_router
from .generation import router as generation_router
from .harness import router as harness_router
from .jobs import router as jobs_router
from .operations import router as operations_router
from .operators import router as operators_router
from .performance_orders import router as performance_orders_router
from .performer_tasks import router as performer_tasks_router
from .qc import router as qc_router
from .songs import router as songs_router
from .system import router as system_router
from .versions import router as versions_router


def build_router() -> APIRouter:
    root = APIRouter(prefix="/api")
    for child in (
        system_router,
        harness_router,
        songs_router,
        assets_router,
        analysis_router,
        jobs_router,
        versions_router,
        diagnosis_router,
        eval_runs_router,
        evidence_router,
        generation_router,
        benchmarks_router,
        operators_router,
        operations_router,
        activities_router,
        qc_router,
        performer_tasks_router,
        performance_orders_router,
    ):
        root.include_router(child)
    return root
