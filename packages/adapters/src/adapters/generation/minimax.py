"""MiniMax Music Generation adapter.

This module is deliberately provider-only: it performs no rights, evaluation,
or product-policy decisions.  Callers must opt into a provider call and keep
the returned file behind the application's normal version/evidence boundary.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from media_core import ExecutionProvenance

from .base import (
    GeneratedAsset,
    GenerationCandidate,
    GenerationCapabilities,
    GenerationRequest,
    GenerationResult,
    ProviderEconomics,
    ProviderPolicy,
)

MINIMAX_MUSIC_URL = "https://tokenhub.tencentmaas.com/v1/wand/minimax-music/generation"
GMI_MINIMAX_REQUEST_URL = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"
DEFAULT_MODEL = "minimax-music-v2.6"
GMI_DEFAULT_MODEL = "minimax-music-3.0"
DEFAULT_SAMPLE_RATE = 44_100
DEFAULT_BITRATE = 256_000
MAX_PROMPT_LENGTH = 2_000
MAX_LYRICS_LENGTH = 3_500

RequestFn = Callable[[Mapping[str, Any]], Mapping[str, Any]]
PollFn = Callable[[str], Mapping[str, Any]]
DownloadFn = Callable[[str], bytes]
ProviderName = Literal["tencent", "gmi"]


class MiniMaxError(RuntimeError):
    """A provider request failed or returned an unverifiable response."""


class MiniMaxMusicProvider:
    """Provider-neutral generation contract backed by MiniMax's REST API."""

    capabilities = GenerationCapabilities(provider_id="minimax", max_duration_seconds=None)
    economics = ProviderEconomics(
        provider_id="minimax", cost_per_generation_usd=0.0, typical_latency_seconds=0.0
    )
    # Rights are intentionally unknown.  No caller may infer commercial
    # permission from a successful technical response.
    policy = ProviderPolicy(
        provider_id="minimax", commercial_use=False, output_rights_profile="unknown"
    )

    def __init__(
        self,
        api_key: str,
        *,
        output_dir: Path = Path("runtime/generated/minimax"),
        endpoint: str = MINIMAX_MUSIC_URL,
        timeout_seconds: float = 120.0,
        provider: ProviderName = "tencent",
        request_fn: RequestFn | None = None,
        poll_fn: PollFn | None = None,
        download_fn: DownloadFn | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError(
                "MiniMax API key must be provided through a provider environment variable"
            )
        if timeout_seconds <= 0:
            raise ValueError("MiniMax timeout_seconds must be positive")
        if provider not in {"tencent", "gmi"}:
            raise ValueError("provider must be tencent or gmi")
        self._api_key = api_key.strip()
        self._output_dir = output_dir
        self._endpoint = endpoint
        self._timeout = timeout_seconds
        self._provider: ProviderName = provider
        self._request_fn = request_fn
        self._poll_fn = poll_fn
        self._download_fn = download_fn

    @classmethod
    def from_env(
        cls, *, provider: ProviderName | None = None, **kwargs: Any
    ) -> MiniMaxMusicProvider:
        """Build a provider from environment variables without logging credentials.

        GMI is the default backend when its credential is configured.  A caller
        can still select Tencent explicitly with ``provider="tencent"`` or
        ``MINIMAX_PROVIDER=tencent``.
        """

        tencent_key = os.environ.get("TENCENT_MINIMAX_API_KEY") or os.environ.get("MINIMAX_API_KEY")
        gmi_key = os.environ.get("GMI_MINIMAX_API_KEY")
        selected = provider or cast(ProviderName | None, os.environ.get("MINIMAX_PROVIDER"))
        if selected is None:
            # The deployment's preferred backend is GMI.  Fall back to Tencent
            # only when GMI is not configured, preserving single-key setups.
            selected = "gmi" if gmi_key or not tencent_key else "tencent"
        if selected not in {"tencent", "gmi"}:
            raise MiniMaxError("MINIMAX_PROVIDER must be tencent or gmi")
        api_key = gmi_key if selected == "gmi" else tencent_key
        if not api_key:
            variable = "GMI_MINIMAX_API_KEY" if selected == "gmi" else "TENCENT_MINIMAX_API_KEY"
            raise MiniMaxError(f"{variable} is not set")
        default_endpoint = GMI_MINIMAX_REQUEST_URL if selected == "gmi" else MINIMAX_MUSIC_URL
        endpoint_name = "GMI_MINIMAX_ENDPOINT" if selected == "gmi" else "TENCENT_MINIMAX_ENDPOINT"
        endpoint = kwargs.pop("endpoint", os.environ.get(endpoint_name, default_endpoint))
        kwargs.setdefault("provider", selected)
        if selected == "gmi":
            kwargs.setdefault(
                "timeout_seconds",
                float(os.environ.get("GMI_MINIMAX_TIMEOUT_SECONDS", "600")),
            )
        return cls(api_key, endpoint=endpoint, **kwargs)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        if not isinstance(request, GenerationRequest):
            raise TypeError("MiniMax provider accepts GenerationRequest")
        if not request.prompt or len(request.prompt) > MAX_PROMPT_LENGTH:
            raise ValueError(f"prompt must contain 1-{MAX_PROMPT_LENGTH} characters")
        lyrics = request.parameters.get("lyrics")
        if lyrics is not None and (not isinstance(lyrics, str) or len(lyrics) > MAX_LYRICS_LENGTH):
            raise ValueError(f"lyrics must contain at most {MAX_LYRICS_LENGTH} characters")

        default_model = GMI_DEFAULT_MODEL if self._provider == "gmi" else DEFAULT_MODEL
        model = _text(request.parameters.get("model"), default_model)
        output_dir = _output_dir(request.parameters.get("output_dir"), self._output_dir)
        audio_setting = self._audio_setting(request.parameters)
        candidates: list[GenerationCandidate] = []
        request_ids: list[str] = []
        hashes: list[str] = []
        for index in range(request.candidates):
            payload = self._payload(request, model, audio_setting, lyrics)
            response = self._request(payload)
            if self._provider == "gmi":
                response, request_id, audio = self._gmi_result(response)
            else:
                data = _mapping(response.get("data"))
                base_resp = _mapping(response.get("base_resp"))
                status_code = base_resp.get("status_code", 0)
                if status_code not in (0, "0", None):
                    message = _text(base_resp.get("status_msg"), "provider rejected request")
                    raise MiniMaxError(f"MiniMax request rejected ({status_code}): {message}")
                audio_hex = data.get("audio")
                if not isinstance(audio_hex, str) or not audio_hex:
                    raise MiniMaxError("MiniMax response did not contain hex audio data")
                try:
                    audio = bytes.fromhex(audio_hex.removeprefix("0x"))
                except ValueError as exc:
                    raise MiniMaxError("MiniMax returned invalid hex audio data") from exc
                if not audio:
                    raise MiniMaxError("MiniMax returned empty audio data")
                request_id = _text(response.get("trace_id"), "unknown")
            digest = hashlib.sha256(audio).hexdigest()
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"minimax-{uuid.uuid4().hex}.mp3"
            output_path.write_bytes(audio)
            extra = _mapping(response.get("extra_info"))
            if self._provider == "gmi":
                extra = _mapping(response.get("outcome"))
            sample_rate = _positive_int(
                extra.get("music_sample_rate") or extra.get("sample_rate"),
                audio_setting["sample_rate"],
            )
            duration_seconds = _duration_seconds(
                extra,
                audio,
                bitrate=audio_setting["bitrate"],
                provider=self._provider,
            )
            duration_samples = max(1, round(duration_seconds * sample_rate))
            asset = GeneratedAsset(
                uri=output_path.resolve().as_uri(),
                content_hash=digest,
                role="audio.master",
                sample_rate=sample_rate,
                duration_samples=duration_samples,
            )
            candidates.append(GenerationCandidate(index=index, assets=(asset,)))
            hashes.append(digest)
            request_ids.append(request_id)

        output_hash = hashlib.sha256("".join(hashes).encode("ascii")).hexdigest()
        return GenerationResult(
            candidates=tuple(candidates),
            provenance=ExecutionProvenance(
                provider="minimax",
                provider_model=model,
                request_id=",".join(request_ids),
                timestamp=datetime.now(UTC).isoformat(),
                output_hash=output_hash,
                prompt=request.prompt,
                parameters={
                    "audio_setting": audio_setting,
                    "candidate_count": request.candidates,
                    "backend": self._provider,
                },
            ),
        )

    def _payload(
        self,
        request: GenerationRequest,
        model: str,
        audio_setting: Mapping[str, Any],
        lyrics: object,
    ) -> dict[str, Any]:
        if self._provider == "gmi":
            payload: dict[str, Any] = {
                "model": model,
                "payload": {
                    "prompt": request.prompt,
                    "lyrics": lyrics if isinstance(lyrics, str) else "",
                    "is_instrumental": bool(request.parameters.get("is_instrumental", False)),
                    "sample_rate": audio_setting["sample_rate"],
                    "bitrate": audio_setting["bitrate"],
                    "format": audio_setting["format"],
                },
            }
            if request.parameters.get("lyrics_optimizer") is not None:
                payload["payload"]["lyrics_optimizer"] = bool(
                    request.parameters["lyrics_optimizer"]
                )
            return payload
        payload = {
            "model": model,
            "prompt": request.prompt,
            "output_format": "hex",
            "stream": False,
            "audio_setting": dict(audio_setting),
        }
        if isinstance(lyrics, str) and lyrics:
            payload["lyrics"] = lyrics
        for key in ("is_instrumental", "lyrics_optimizer", "aigc_watermark"):
            if request.parameters.get(key) is not None:
                payload[key] = bool(request.parameters[key])
        return payload

    def _gmi_result(self, initial: Mapping[str, Any]) -> tuple[Mapping[str, Any], str, bytes]:
        request_id = _text(initial.get("request_id"), "unknown")
        response = initial
        audio_url = _audio_url(response)
        status = _text(response.get("status"), "")
        if not audio_url and request_id != "unknown" and status.lower() not in {"failed", "error"}:
            response = self._poll_gmi(request_id)
            audio_url = _audio_url(response)
        if _text(response.get("status"), "").lower() in {"failed", "error"}:
            message = _text(response.get("error"), "provider rejected request")
            raise MiniMaxError(f"GMI MiniMax request failed: {message}")
        if not audio_url:
            raise MiniMaxError("GMI response did not contain a completed audio URL")
        if audio_url.startswith("data:audio/") and "," in audio_url:
            import base64

            try:
                return response, request_id, base64.b64decode(audio_url.split(",", 1)[1])
            except ValueError as exc:
                raise MiniMaxError("GMI returned invalid base64 audio data") from exc
        return response, request_id, self._download(audio_url)

    def _poll_gmi(self, request_id: str) -> Mapping[str, Any]:
        import time

        interval = max(0.1, float(os.environ.get("GMI_MINIMAX_POLL_INTERVAL_SECONDS", "5")))
        deadline = datetime.now(UTC).timestamp() + self._timeout
        while datetime.now(UTC).timestamp() < deadline:
            response = self._poll_fn(request_id) if self._poll_fn else self._get(request_id)
            status = _text(response.get("status"), "").lower()
            terminal = status in {"success", "completed", "finished", "failed", "error"}
            if terminal or _audio_url(response):
                return response
            time.sleep(interval)
        raise MiniMaxError(f"GMI request {request_id} timed out after {self._timeout:g}s")

    def _get(self, request_id: str) -> Mapping[str, Any]:
        return self._http_json(f"{self._endpoint.rstrip('/')}/{request_id}", None, method="GET")

    def _download(self, url: str) -> bytes:
        if self._download_fn is not None:
            audio = self._download_fn(url)
        else:
            try:
                with urllib.request.urlopen(url, timeout=self._timeout) as response:
                    audio = response.read()
            except (urllib.error.HTTPError, urllib.error.URLError) as exc:
                raise MiniMaxError(f"GMI audio download failed: {exc}") from exc
        if not audio:
            raise MiniMaxError("GMI returned empty audio data")
        return audio

    def _audio_setting(self, parameters: Mapping[str, Any]) -> dict[str, Any]:
        configured = parameters.get("audio_setting")
        if configured is None:
            configured = {}
        if not isinstance(configured, Mapping):
            raise ValueError("audio_setting must be an object")
        sample_rate = _positive_int(configured.get("sample_rate"), DEFAULT_SAMPLE_RATE)
        bitrate = _positive_int(configured.get("bitrate"), DEFAULT_BITRATE)
        format_ = _text(configured.get("format"), "mp3").lower()
        if format_ not in {"mp3", "wav", "pcm"}:
            raise ValueError("audio_setting.format must be mp3, wav, or pcm")
        return {"sample_rate": sample_rate, "bitrate": bitrate, "format": format_}

    def _request(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        if self._request_fn is not None:
            return self._request_fn(payload)
        return self._http_json(self._endpoint, payload)

    def _http_json(
        self, endpoint: str, payload: Mapping[str, Any] | None, *, method: str = "POST"
    ) -> Mapping[str, Any]:
        body = (
            json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        )
        request = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read(512).decode("utf-8", errors="replace")
            raise MiniMaxError(f"{self._provider} MiniMax HTTP {exc.code}: {detail[:200]}") from exc
        except urllib.error.URLError as exc:
            raise MiniMaxError(f"{self._provider} MiniMax connection failed: {exc.reason}") from exc
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MiniMaxError(f"{self._provider} MiniMax returned a non-JSON response") from exc
        if not isinstance(decoded, Mapping):
            raise MiniMaxError(f"{self._provider} MiniMax response must be a JSON object")
        return cast(Mapping[str, Any], decoded)


def _audio_url(response: Mapping[str, Any]) -> str | None:
    """Extract GMI's model-specific audio artifact from an outcome object."""

    def walk(value: object) -> str | None:
        if isinstance(value, Mapping):
            for key in ("audio_url", "audio", "url", "media_url"):
                candidate = value.get(key)
                is_audio_url = isinstance(candidate, str) and (
                    candidate.startswith("http") or candidate.startswith("data:audio/")
                )
                if is_audio_url:
                    return candidate
                if isinstance(candidate, list):
                    for item in candidate:
                        found = walk(item)
                        if found:
                            return found
            for child in value.values():
                found = walk(child)
                if found:
                    return found
        elif isinstance(value, list):
            for child in value:
                found = walk(child)
                if found:
                    return found
        return None

    return walk(response)


def _mapping(value: object) -> Mapping[str, Any]:
    return cast(Mapping[str, Any], value) if isinstance(value, Mapping) else {}


def _text(value: object, fallback: str) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else fallback


def _positive_int(value: object, fallback: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) <= 0:
        return fallback
    return int(value)


def _positive_number(value: object, fallback: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) <= 0:
        return fallback
    return float(value)


def _duration_seconds(
    metadata: Mapping[str, Any],
    audio: bytes,
    *,
    bitrate: int,
    provider: ProviderName,
) -> float:
    """Resolve duration without claiming precision the provider did not return."""

    if provider == "tencent":
        duration_ms = _positive_number(metadata.get("music_duration"), 0.0)
        if duration_ms > 0:
            return duration_ms / 1000.0
    else:
        duration_seconds = _positive_number(metadata.get("duration_seconds"), 0.0)
        if duration_seconds > 0:
            return duration_seconds
        duration_ms = _positive_number(metadata.get("duration_ms"), 0.0)
        if duration_ms > 0:
            return duration_ms / 1000.0
        duration = _positive_number(metadata.get("duration"), 0.0)
        if duration > 0:
            # GMI model outcomes conventionally expose duration in seconds.
            return duration
    if bitrate > 0 and audio:
        return max(0.001, len(audio) * 8 / bitrate)
    return 0.001


def _output_dir(value: object, fallback: Path) -> Path:
    if value is None:
        return fallback
    if not isinstance(value, (str, Path)) or not str(value).strip():
        raise ValueError("output_dir must be a non-empty path")
    return Path(value)


__all__ = [
    "DEFAULT_MODEL",
    "GMI_DEFAULT_MODEL",
    "GMI_MINIMAX_REQUEST_URL",
    "MINIMAX_MUSIC_URL",
    "MiniMaxError",
    "MiniMaxMusicProvider",
]
