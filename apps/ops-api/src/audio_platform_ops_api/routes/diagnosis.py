from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import DiagnosisResult
from ..schemas import DiagnosisRequest
from ..security import OperatorIdentity, require_roles
from .common import require_idempotency, service, translate_error

router = APIRouter(tags=["diagnosis"])


@router.post("/versions/{version_id}/diagnosis", responses={200: {"model": DiagnosisResult}})
def diagnosis(
    request: Request,
    version_id: str,
    body: DiagnosisRequest,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.diagnose(version_id, body.policy_id),
                operator_id=identity.operator_id,
                action="version.diagnose",
                resource_type="version",
                resource_id=version_id,
                details={"policy_id": body.policy_id},
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc
