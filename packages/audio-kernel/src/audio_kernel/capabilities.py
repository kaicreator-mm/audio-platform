"""Typed audio capability contracts.

The platform names capabilities, never third-party Python APIs.  Concrete
providers live in ``audio-providers`` and may be absent at runtime.  This file
is intentionally stdlib-only so importing domain code never imports NumPy,
Torch, FFmpeg wrappers, or license-gated libraries.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable


class CapabilityCategory(StrEnum):
    PROBE = "probe"
    DECODE = "decode"
    MEASURE = "measure"
    ANALYZE = "analyze"
    TRANSFORM = "transform"
    MODEL = "model"


class Availability(StrEnum):
    AVAILABLE = "available"
    MISSING_DEPENDENCY = "missing_dependency"
    MISSING_BINARY = "missing_binary"
    REQUIRES_MODEL = "requires_model"
    LICENSE_GATED = "license_gated"
    DISABLED = "disabled"


@dataclass(frozen=True, slots=True)
class AudioCapability:
    capability_id: str
    category: CapabilityCategory
    provider: str
    provider_version: str | None = None
    license_expression: str = "UNKNOWN"
    input_types: tuple[str, ...] = ("audio/*",)
    output_types: tuple[str, ...] = ("application/json",)
    parameter_schema: Mapping[str, object] = field(default_factory=dict)
    deterministic: bool = True
    destructive: bool = False
    preview_supported: bool = False
    availability: Availability = Availability.AVAILABLE
    detail: str = ""

    def __post_init__(self) -> None:
        if not self.capability_id or "." not in self.capability_id:
            raise ValueError("capability_id must be a non-empty namespaced id")
        if not self.provider:
            raise ValueError("provider is required")
        object.__setattr__(self, "parameter_schema", dict(self.parameter_schema))


@dataclass(frozen=True, slots=True)
class CapabilityResult:
    capability_id: str
    payload: Mapping[str, object]
    artifact_uris: tuple[str, ...] = ()
    measurements: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", dict(self.payload))
        object.__setattr__(self, "measurements", dict(self.measurements))


@runtime_checkable
class AudioCapabilityProvider(Protocol):
    def capabilities(self) -> tuple[AudioCapability, ...]: ...

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult: ...


class CapabilityNotRegistered(KeyError):
    pass


class CapabilityUnavailable(RuntimeError):
    pass


class AudioTruncationError(ValueError):
    """Input audio declares more content than the file actually contains.

    Third-party readers (libsndfile, scipy.io.wavfile, ffmpeg) accept truncated
    containers and silently return partial data (LOCAL-07 fail-open finding).
    Providers raise this instead of processing a partial read; the message
    names the failed check and carries the observed and expected values.
    Subclasses ValueError because a truncated file is invalid input.
    """

    pass


class AudioNonFiniteError(ValueError):
    """Audio contains non-finite samples (NaN/Inf) at a validated boundary.

    Checked at two boundaries: decoded input (a FLOAT container can carry
    NaN/Inf verbatim) and processed output before any artifact is written —
    noisereduce 3.0.3 returns an all-NaN result for pure-silence input
    (LOCAL-07 fail-open finding: the NaN was quantized by sf.write into a
    full-scale garbage artifact and reported as success). Providers raise
    this instead of processing or persisting such audio; the message names
    the failed check and carries the observed counts. Subclasses ValueError
    because non-finite audio is invalid data, not an infrastructure fault.
    """

    pass


class CapabilityRegistry:
    """Provider-neutral registry with fail-loud duplicate handling."""

    def __init__(self) -> None:
        self._providers: dict[str, AudioCapabilityProvider] = {}
        self._capabilities: dict[str, AudioCapability] = {}
        self._capability_providers: dict[str, AudioCapabilityProvider] = {}

    def register(self, provider: AudioCapabilityProvider) -> None:
        provider_name = provider.__class__.__module__ + "." + provider.__class__.__qualname__
        capabilities = provider.capabilities()
        for capability in capabilities:
            existing = self._capabilities.get(capability.capability_id)
            if existing is not None and existing != capability:
                raise ValueError(f"capability already registered: {capability.capability_id}")
        self._providers[provider_name] = provider
        for capability in capabilities:
            self._capabilities[capability.capability_id] = capability
            self._capability_providers[capability.capability_id] = provider

    def describe(self, capability_id: str) -> AudioCapability:
        try:
            return self._capabilities[capability_id]
        except KeyError as exc:
            raise CapabilityNotRegistered(capability_id) from exc

    def list(self) -> tuple[AudioCapability, ...]:
        return tuple(self._capabilities[key] for key in sorted(self._capabilities))

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        capability = self.describe(capability_id)
        if capability.availability != Availability.AVAILABLE:
            raise CapabilityUnavailable(
                f"{capability_id} is {capability.availability}: {capability.detail}"
            )
        validated = validate_parameters(capability.parameter_schema, parameters or {})
        provider = self._capability_providers.get(capability_id)
        if provider is None:
            raise CapabilityNotRegistered(capability_id)
        return provider.execute(capability_id, source_uri=source_uri, parameters=validated)


def validate_parameters(
    schema: Mapping[str, object], parameters: Mapping[str, object]
) -> dict[str, object]:
    """Validate the intentionally small JSON-Schema subset used by capabilities.

    Keeping this validator stdlib-only prevents optional provider dependencies
    from leaking into domain imports. Providers still perform semantic checks.
    """

    values = dict(parameters)
    if not schema:
        return values
    required = schema.get("required", ())
    if isinstance(required, (list, tuple)):
        missing = [name for name in required if isinstance(name, str) and name not in values]
        if missing:
            raise ValueError(f"missing required parameters: {', '.join(missing)}")
    properties = schema.get("properties", {})
    if not isinstance(properties, Mapping):
        return values
    for name, value in values.items():
        spec = properties.get(name)
        if not isinstance(spec, Mapping):
            # Extra metadata is allowed because providers may evolve without a
            # core release; known fields are nevertheless type/range checked.
            continue
        expected = spec.get("type")
        if expected == "string" and not isinstance(value, str):
            raise ValueError(f"{name} must be a string")
        if expected == "boolean" and not isinstance(value, bool):
            raise ValueError(f"{name} must be a boolean")
        if expected == "integer" and (isinstance(value, bool) or not isinstance(value, int)):
            raise ValueError(f"{name} must be an integer")
        if expected == "number" and (
            isinstance(value, bool) or not isinstance(value, (int, float))
        ):
            raise ValueError(f"{name} must be numeric")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            minimum = spec.get("minimum")
            exclusive = spec.get("exclusiveMinimum")
            maximum = spec.get("maximum")
            if isinstance(minimum, (int, float)) and value < minimum:
                raise ValueError(f"{name} must be >= {minimum}")
            if isinstance(exclusive, (int, float)) and value <= exclusive:
                raise ValueError(f"{name} must be > {exclusive}")
            if isinstance(maximum, (int, float)) and value > maximum:
                raise ValueError(f"{name} must be <= {maximum}")
        enum = spec.get("enum")
        if isinstance(enum, (list, tuple)) and value not in enum:
            raise ValueError(f"{name} must be one of {enum}")
    return values


__all__ = [
    "AudioCapability",
    "AudioCapabilityProvider",
    "AudioNonFiniteError",
    "AudioTruncationError",
    "Availability",
    "CapabilityCategory",
    "CapabilityNotRegistered",
    "CapabilityRegistry",
    "CapabilityResult",
    "CapabilityUnavailable",
    "validate_parameters",
]
