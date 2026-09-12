"""Analysis orchestration: claim, run, complete and persist one analysis job."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast

from ..errors import (
    ApplicationConflict,
    CapabilityUnavailable,
    NotFound,
)


def _timestamp() -> str:
    from burmese_music.application.library import timestamp

    return timestamp()


def run_analysis(service: Any, job_id: str) -> Mapping[str, Any]:
    job = cast(Mapping[str, Any] | None, service.repository.get_job(job_id))
    if job is None:
        raise NotFound("job was not found")
    if job["state"] in {"cancelled", "succeeded"}:
        return job
    claim = getattr(service.repository, "claim_job", None)
    if callable(claim):
        try:
            claimed = cast(Mapping[str, Any] | None, claim(job_id))
        except (KeyError, RuntimeError) as exc:
            raise ApplicationConflict("job could not be claimed", code="state_conflict") from exc
        if claimed is None:
            return service.repository.get_job(job_id) or job
        job = claimed
    else:  # pragma: no cover - compatibility with stores without claims
        job = cast(
            Mapping[str, Any],
            service.repository.update_job(
                job_id,
                state="running",
                attempt_count=job["attempt_count"] + 1,
                progress=5,
                started_at=_timestamp(),
                heartbeat_at=_timestamp(),
            ),
        )
    from ..jobs.transitions import project_job_progress

    project_job_progress(service, job_id, job)
    if job.get("cancel_requested"):
        cancelled = service.repository.update_job(
            job_id,
            state="cancelled",
            progress=100,
            error_code="cancelled",
            error_message="job was cancelled before execution",
            finished_at=_timestamp(),
        )
        project_job_progress(service, job_id, cancelled)
        return cancelled
    try:
        import hashlib

        payload = job["payload"]
        version = service.get_version(payload["input_version_id"])
        asset_links = version.get("asset_links", [])
        if not asset_links:
            raise ApplicationConflict("version has no assets", code="content_conflict")
        asset = asset_links[0]["asset"]
        path = service._materialize_asset(asset)
        updated = service.repository.update_job(job_id, progress=70, heartbeat_at=_timestamp())
        project_job_progress(service, job_id, updated)
        from burmese_music.application.library import canonical_json, probe_media

        metadata = probe_media(path)
        result = {
            "analyzer_kind": payload["analyzer_kind"],
            "asset_id": asset["id"],
            "content_hash": asset["content_hash"],
            "metadata": metadata,
        }
        artifact_bytes = canonical_json(result).encode("utf-8")
        artifact_hash = hashlib.sha256(artifact_bytes).hexdigest()
        from adapters.storage import artifact_key

        artifact_uri = service.object_store.put(
            "artifacts",
            artifact_key(artifact_hash),
            artifact_bytes,
            media_type="application/json",
        )
        return complete_analysis(
            service,
            job_id,
            expected_state="running",
            operation_id=f"operation_{job_id}",
            input_roles={"source": version["id"]},
            output_assets=(
                {
                    "asset_id": asset["id"],
                    "role": "analysis.result",
                    "version_id": f"version_{job_id}",
                    "operation_type": "analysis.version",
                    "parameters": payload.get("parameters", {}),
                },
            ),
            artifacts=(
                {
                    "result": result,
                    "payload_uri": artifact_uri,
                    "payload_hash": artifact_hash,
                },
            ),
        )
    except CapabilityUnavailable as exc:
        return _finish_failed(service, job_id, exc.code, str(exc))
    except ApplicationConflict as exc:
        return _finish_failed(service, job_id, exc.code, str(exc))
    except Exception as exc:
        return _finish_failed(service, job_id, "handler_failed", str(exc))


def complete_analysis(
    service: Any,
    job_id: str,
    *,
    expected_state: str = "running",
    operation_id: str | None = None,
    input_roles: Mapping[str, str] | None = None,
    output_assets: Sequence[Mapping[str, Any]] = (),
    artifacts: Sequence[Mapping[str, Any]] = (),
) -> Mapping[str, Any]:
    """Persist an analyzer result as one operation and one output version.

    The worker performs object I/O and produces immutable assets before
    calling this command.  This method only links those already-verified
    assets and artifacts to the version graph, validates all references,
    and then records the durable job result.  Missing or ambiguous output
    metadata fails closed as ``result_integrity_error``.
    """

    job = service.get_job(job_id)
    if job.get("state") != expected_state:
        raise ApplicationConflict("analysis job state changed", code="state_conflict")
    if job.get("cancel_requested"):
        return _cancel_before_completion(service, job_id)
    if len(output_assets) != 1:
        raise ApplicationConflict(
            "analysis completion must contain exactly one output asset",
            code="result_integrity_error",
        )
    source_version_id = str(job.get("payload", {}).get("input_version_id", ""))
    normalized_inputs = dict(
        input_roles or ({"source": source_version_id} if source_version_id else {})
    )
    if not normalized_inputs or any(
        not isinstance(role, str)
        or not role.strip()
        or not isinstance(version_id, str)
        or not version_id
        for role, version_id in normalized_inputs.items()
    ):
        raise ApplicationConflict(
            "analysis completion requires labelled input versions",
            code="result_integrity_error",
        )
    input_versions: dict[str, Mapping[str, Any]] = {}
    for role, version_id in normalized_inputs.items():
        try:
            input_versions[role] = service.get_version(version_id)
        except NotFound as exc:
            raise ApplicationConflict(
                "analysis input version is missing", code="result_integrity_error"
            ) from exc
    output_spec = output_assets[0]
    role = str(output_spec.get("role", "analysis.output")).strip()
    if not role:
        raise ApplicationConflict("analysis output role is required", code="result_integrity_error")
    asset_id = output_spec.get("asset_id")
    if not isinstance(asset_id, str) and isinstance(output_spec.get("asset"), Mapping):
        asset_id = output_spec["asset"].get("id")
    if not isinstance(asset_id, str) or not asset_id:
        raise ApplicationConflict(
            "analysis output must reference an existing asset",
            code="result_integrity_error",
        )
    output_asset = service.repository.get_asset(asset_id)
    if output_asset is None:
        raise ApplicationConflict("analysis output asset is missing", code="result_integrity_error")
    song_id = str(next(iter(input_versions.values())).get("song_id", ""))
    if not song_id or any(version.get("song_id") != song_id for version in input_versions.values()):
        raise ApplicationConflict(
            "analysis input versions belong to different songs",
            code="result_integrity_error",
        )
    output_version_id = output_spec.get("version_id")
    if output_version_id is not None and not isinstance(output_version_id, str):
        raise ApplicationConflict(
            "analysis output version id is invalid", code="result_integrity_error"
        )
    try:
        with service._transaction() as transaction:
            result = persist_analysis_completion(
                service=service,
                job=job,
                job_id=job_id,
                song_id=song_id,
                role=role,
                asset_id=asset_id,
                output_version_id=output_version_id,
                operation_id=operation_id,
                normalized_inputs=normalized_inputs,
                output_spec=output_spec,
                artifacts=artifacts,
            )
            commit = getattr(transaction, "commit", None)
            if callable(commit):
                commit()
            return result
    except ApplicationConflict:
        raise
    except (KeyError, TypeError, ValueError, RuntimeError) as exc:
        raise ApplicationConflict(
            "analysis result could not be linked atomically",
            code="result_integrity_error",
        ) from exc
    except Exception as exc:
        return _finish_failed(service, job_id, "handler_failed", str(exc))


def persist_analysis_completion(
    *,
    service: Any,
    job: Mapping[str, Any],
    job_id: str,
    song_id: str,
    role: str,
    asset_id: str,
    output_version_id: str | None,
    operation_id: str | None,
    normalized_inputs: Mapping[str, str],
    output_spec: Mapping[str, Any],
    artifacts: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any]:
    """Write the version graph, artifacts, activity, audit and job result."""

    import hashlib

    from burmese_music.application.library import _jsonable, canonical_json

    output_version = service.repository.create_version(
        song_id=song_id,
        asset_id=asset_id,
        role=role,
        operator_id=str(job["requested_by"]),
        version_id=output_version_id,
    )
    selected_operation_id = operation_id or f"operation_{job_id}"
    operation = service.repository.create_operation(
        operation_id=selected_operation_id,
        operation_type=str(output_spec.get("operation_type", "analysis.version")),
        output_version_id=output_version["id"],
        input_version_ids_by_role=normalized_inputs,
        parameters=_jsonable(output_spec.get("parameters", {})),
        execution_record_id=job_id,
    )
    artifact_ids: list[str] = []
    for artifact_spec in artifacts:
        if not isinstance(artifact_spec, Mapping):
            raise ValueError("artifact specification must be an object")
        result = artifact_spec.get("result")
        if not isinstance(result, Mapping):
            raise ValueError("analysis artifact result must be an object")
        expected_payload_hash = hashlib.sha256(canonical_json(result).encode("utf-8")).hexdigest()
        supplied_payload_hash = artifact_spec.get("payload_hash")
        if supplied_payload_hash is not None and supplied_payload_hash != expected_payload_hash:
            raise ApplicationConflict(
                "analysis artifact payload hash does not match its result",
                code="result_integrity_error",
            )
        artifact = service.repository.create_analysis_artifact(
            output_version["id"],
            _jsonable(result),
            str(job["requested_by"]),
            payload_uri=(
                str(artifact_spec["payload_uri"])
                if artifact_spec.get("payload_uri") is not None
                else None
            ),
            payload_hash=(
                str(artifact_spec["payload_hash"])
                if artifact_spec.get("payload_hash") is not None
                else None
            ),
        )
        artifact_ids.append(str(artifact["id"]))
    service.repository.create_activity(
        song_id=song_id,
        kind="analysis.completed",
        actor_id=str(job["requested_by"]),
        operation_id=operation["id"],
        activity_id=f"activity_{job_id}",
        details={
            "job_id": job_id,
            "operation_id": operation["id"],
            "output_version_id": output_version["id"],
            "artifact_ids": artifact_ids,
            "artifact_id": artifact_ids[0] if len(artifact_ids) == 1 else None,
        },
    )
    result = {
        "operation_id": operation["id"],
        "output_version_id": output_version["id"],
        "artifact_ids": artifact_ids,
    }
    service.repository.add_audit(
        operator_id=str(job["requested_by"]),
        action="analysis.complete",
        resource_type="job",
        resource_id=job_id,
        correlation_id=job.get("correlation_id"),
        details={"output_version_id": output_version["id"], "artifact_ids": artifact_ids},
    )
    import typing as _t

    from ..jobs.transitions import finish_job

    return _t.cast(
        Mapping[str, Any],
        finish_job(
            service,
            job_id,
            next_state="succeeded",
            operation_id=operation["id"],
            result=result,
            progress=100,
            error=None,
            finished_at=_timestamp(),
            heartbeat_at=_timestamp(),
        ),
    )


def _cancel_before_completion(service: Any, job_id: str) -> Mapping[str, Any]:
    from ..jobs.transitions import finish_job

    return finish_job(
        service,
        job_id,
        next_state="cancelled",
        progress=100,
        error_code="cancelled",
        error_message="job cancellation was requested before completion",
        finished_at=_timestamp(),
    )


def _finish_failed(service: Any, job_id: str, code: str, message: str) -> Mapping[str, Any]:
    from ..jobs.transitions import finish_job

    return finish_job(
        service,
        job_id,
        next_state="failed",
        progress=100,
        error_code=code,
        error_message=message,
        finished_at=_timestamp(),
    )


__all__ = ["complete_analysis", "persist_analysis_completion", "run_analysis"]
