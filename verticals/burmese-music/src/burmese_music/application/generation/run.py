"""Generation orchestration: run one guarded provider generation job."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from ..errors import ApplicationConflict, CapabilityUnavailable, NotFound


def _timestamp() -> str:
    from burmese_music.application.library import timestamp

    return timestamp()


def run_generation(service: Any, job_id: str) -> Mapping[str, Any]:
    """Run a provider generation job and persist one immutable version/candidate.

    The provider call is deliberately guarded by ``human_gates_enabled``;
    the technical implementation is complete, but an internal profile must
    opt in explicitly before any paid/provider-backed work is performed.
    """

    import hashlib

    from adapters.storage import PRIMARY, asset_key

    from burmese_music.application.library import _file_uri_path

    from ..analysis.run import _finish_failed
    from ..jobs.transitions import finish_job, project_job_progress

    job = cast(Mapping[str, Any] | None, service.repository.get_job(job_id))
    if job is None:
        raise NotFound("job was not found")
    if job.get("state") in {"succeeded", "cancelled", "failed"}:
        return job
    claim = getattr(service.repository, "claim_job", None)
    if not callable(claim):
        raise CapabilityUnavailable("job claim adapter is unavailable")
    claimed = cast(Mapping[str, Any] | None, claim(job_id))
    if claimed is None:
        return service.repository.get_job(job_id) or job

    project_job_progress(service, job_id, claimed)
    if claimed.get("cancel_requested"):
        return finish_job(
            service,
            job_id,
            next_state="cancelled",
            progress=100,
            error_code="cancelled",
            error_message="job was cancelled before execution",
            finished_at=_timestamp(),
        )
    if not service.human_gates_enabled:
        return finish_job(
            service,
            job_id,
            next_state="failed",
            progress=100,
            error_code="human_gate_missing",
            error_message=(
                "synthetic voice execution is disabled until its evidence gates are accepted"
            ),
            finished_at=_timestamp(),
        )
    try:
        payload = cast(Mapping[str, Any], job.get("payload", {}))
        song_id = str(payload.get("song_id", ""))
        service.get_song(song_id)
        parameters = payload.get("parameters")
        if not isinstance(parameters, Mapping):
            parameters = {}
        prompt = parameters.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("generation parameters.prompt must be non-empty")
        from adapters.generation.base import GenerationRequest as ProviderRequest
        from adapters.generation.minimax import MiniMaxMusicProvider

        provider_id = str(payload.get("provider_id", "minimax"))
        if provider_id != "minimax":
            raise CapabilityUnavailable("only the MiniMax music provider is configured")
        model_id = str(payload.get("model_id", ""))
        provider_parameters = dict(parameters)
        if model_id:
            provider_parameters["model"] = model_id
        provider_request = ProviderRequest(
            prompt=prompt.strip(),
            candidates=max(1, int(provider_parameters.pop("candidates", 1))),
            duration_seconds=provider_parameters.pop("duration_seconds", None),
            parameters=provider_parameters,
        )
        updated = service.repository.update_job(job_id, progress=15, heartbeat_at=_timestamp())
        project_job_progress(service, job_id, updated)
        result = MiniMaxMusicProvider.from_env().generate(provider_request)
        candidates: list[dict[str, Any]] = []
        total = max(1, len(result.candidates))
        for offset, candidate in enumerate(result.candidates, start=1):
            output_version: Mapping[str, Any] | None = None
            for generated_asset in candidate.assets:
                path = _file_uri_path(generated_asset.uri)
                if path is None or not path.is_file():
                    raise CapabilityUnavailable("provider returned an unreadable audio asset")
                content = path.read_bytes()
                observed_hash = hashlib.sha256(content).hexdigest()
                if observed_hash != generated_asset.content_hash:
                    raise ApplicationConflict(
                        "provider asset failed its integrity check", code="content_conflict"
                    )
                object_uri = service.object_store.put(
                    PRIMARY.name,
                    asset_key(observed_hash),
                    content,
                    media_type="audio/mpeg",
                )
                asset_id = f"asset_{observed_hash[:32]}"
                asset = service.repository.get_asset(asset_id)
                if asset is None:
                    asset = service.repository.create_asset(
                        asset_id=asset_id,
                        kind="audio.generated",
                        object_uri=object_uri,
                        content_hash=observed_hash,
                        size_bytes=len(content),
                        media_type="audio/mpeg",
                        sample_rate_hz=generated_asset.sample_rate,
                        frame_count=generated_asset.duration_samples,
                        source_path=str(path),
                        metadata={
                            "provider": result.provenance.provider,
                            "provider_model": result.provenance.provider_model,
                            "request_id": result.provenance.request_id,
                            "candidate_index": candidate.index,
                            "role": generated_asset.role,
                        },
                        operator_id=job["requested_by"],
                    )
                output_version = service.repository.get_version_for_asset(song_id, asset_id)
                if output_version is None:
                    output_version = service.repository.create_version(
                        song_id=song_id,
                        asset_id=asset_id,
                        role=generated_asset.role,
                        operator_id=job["requested_by"],
                        version_id=f"version_{job_id}_{candidate.index}",
                    )
            if output_version is None:
                raise CapabilityUnavailable("provider returned no audio asset")
            operation_id = f"operation_{job_id}_{candidate.index}"
            operation = service.repository.get_operation(operation_id)
            if operation is None:
                operation = service.repository.create_operation(
                    operation_id=operation_id,
                    operation_type="audio.generation",
                    output_version_id=output_version["id"],
                    input_version_ids_by_role={},
                    parameters={
                        "provider": result.provenance.provider,
                        "provider_model": result.provenance.provider_model,
                        "request_id": result.provenance.request_id,
                        "candidate_index": candidate.index,
                        "use_case": payload.get("use_case"),
                    },
                    execution_record_id=job_id,
                )
            service.repository.create_activity(
                song_id=song_id,
                kind="generation.completed",
                actor_id=job["requested_by"],
                operation_id=operation["id"],
                details={
                    "job_id": job_id,
                    "output_version_id": output_version["id"],
                    "operation_id": operation["id"],
                    "candidate_index": candidate.index,
                    "provider": result.provenance.provider,
                    "provider_model": result.provenance.provider_model,
                    "request_id": result.provenance.request_id,
                },
            )
            candidates.append(
                {
                    "index": candidate.index,
                    "version_id": output_version["id"],
                    "operation_id": operation["id"],
                }
            )
            updated = service.repository.update_job(
                job_id,
                progress=min(95, round(offset * 90 / total)),
                heartbeat_at=_timestamp(),
            )
            project_job_progress(service, job_id, updated)
        return finish_job(
            service,
            job_id,
            next_state="succeeded",
            progress=100,
            result={
                "provider": result.provenance.provider,
                "provider_model": result.provenance.provider_model,
                "request_id": result.provenance.request_id,
                "candidates": candidates,
                "output_hash": result.provenance.output_hash,
            },
            error=None,
            finished_at=_timestamp(),
        )
    except CapabilityUnavailable as exc:
        return _finish_failed(service, job_id, exc.code, str(exc))
    except ApplicationConflict as exc:
        return _finish_failed(service, job_id, exc.code, str(exc))
    except Exception as exc:
        return _finish_failed(service, job_id, "provider_error", str(exc)[:500])


__all__ = ["run_generation"]
