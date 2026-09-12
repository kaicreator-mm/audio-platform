"""Lazy adapters for common scientific audio libraries."""

from __future__ import annotations

import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from audio_kernel.capabilities import (
    AudioCapability,
    Availability,
    CapabilityCategory,
    CapabilityResult,
)

from ._util import json_scalar, module_status, require_source


class ScientificAudioProvider:
    """SoundFile/librosa/pyloudnorm/soxr adapter without import-time coupling."""

    def capabilities(self) -> tuple[AudioCapability, ...]:
        sf_ok, sf_version = module_status("soundfile")
        librosa_ok, librosa_version = module_status("librosa")
        loud_ok, loud_version = module_status("pyloudnorm")
        soxr_ok, soxr_version = module_status("soxr")
        numpy_ok, numpy_version = module_status("numpy")
        return (
            AudioCapability(
                "audio.pcm.info",
                CapabilityCategory.PROBE,
                "soundfile",
                sf_version,
                "BSD-3-Clause",
                availability=_state(sf_ok, "soundfile"),
            ),
            AudioCapability(
                "audio.analysis.spectral",
                CapabilityCategory.ANALYZE,
                "librosa",
                librosa_version,
                "ISC",
                availability=_state(librosa_ok and sf_ok, "librosa + soundfile"),
                parameter_schema={
                    "type": "object",
                    "properties": {"hop_length": {"type": "integer"}},
                },
            ),
            AudioCapability(
                "audio.analysis.rhythm",
                CapabilityCategory.ANALYZE,
                "librosa",
                librosa_version,
                "ISC",
                availability=_state(librosa_ok and sf_ok, "librosa + soundfile"),
            ),
            AudioCapability(
                "audio.loudness.pyloudnorm",
                CapabilityCategory.MEASURE,
                "pyloudnorm",
                loud_version,
                "MIT",
                availability=_state(loud_ok and sf_ok, "pyloudnorm + soundfile"),
                detail="integrated loudness + LRA; true peak is intentionally not claimed",
            ),
            AudioCapability(
                "audio.analysis.signal",
                CapabilityCategory.ANALYZE,
                "numpy/soundfile",
                numpy_version,
                "BSD-3-Clause",
                availability=_state(numpy_ok and sf_ok, "numpy + soundfile"),
                detail="peak/RMS/DC/crest/phase-correlation deterministic signal summary",
            ),
            AudioCapability(
                "audio.pitch.pyin",
                CapabilityCategory.ANALYZE,
                "librosa-pyin",
                librosa_version,
                "ISC",
                availability=_state(librosa_ok and sf_ok, "librosa + soundfile"),
                parameter_schema={
                    "type": "object",
                    "properties": {
                        "fmin_hz": {"type": "number", "exclusiveMinimum": 0},
                        "fmax_hz": {"type": "number", "exclusiveMinimum": 0},
                    },
                },
                detail=(
                    "model-free pYIN F0 baseline; benchmark before binding singing-vocal profile"
                ),
            ),
            AudioCapability(
                "audio.resample.soxr",
                CapabilityCategory.TRANSFORM,
                "python-soxr",
                soxr_version,
                "LGPL-2.1-or-later",
                input_types=("audio/pcm-array",),
                output_types=("audio/pcm-array",),
                availability=_state(soxr_ok and numpy_ok, "soxr + numpy"),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri", "output_rate"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "output_rate": {"type": "number", "exclusiveMinimum": 0},
                        "quality": {"type": "string"},
                    },
                },
            ),
            AudioCapability(
                "audio.array.numpy",
                CapabilityCategory.DECODE,
                "numpy/soundfile",
                numpy_version,
                "BSD-3-Clause",
                availability=_state(numpy_ok and sf_ok, "numpy + soundfile"),
            ),
        )

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        # Parameters are opaque JSON-style values; consumers coerce with float()/int().
        params: dict[str, Any] = dict(parameters or {})
        if capability_id == "audio.pcm.info":
            path = require_source(source_uri)
            import soundfile as sf

            info = sf.info(str(path))
            return CapabilityResult(
                capability_id,
                {
                    "frames": int(info.frames),
                    "sample_rate": int(info.samplerate),
                    "channels": int(info.channels),
                    "format": str(info.format),
                    "subtype": str(info.subtype),
                    "duration_seconds": float(info.duration),
                },
            )
        if capability_id == "audio.array.numpy":
            path = require_source(source_uri)
            import soundfile as sf

            audio, sample_rate = sf.read(str(path), dtype="float32", always_2d=True)
            return CapabilityResult(
                capability_id,
                {
                    "frames": int(audio.shape[0]),
                    "channels": int(audio.shape[1]),
                    "sample_rate": int(sample_rate),
                    "peak": float(abs(audio).max(initial=0.0)),
                },
            )
        if capability_id == "audio.loudness.pyloudnorm":
            path = require_source(source_uri)
            import pyloudnorm as pyln
            import soundfile as sf

            audio, rate = sf.read(str(path), dtype="float64", always_2d=False)
            meter = pyln.Meter(rate)
            try:
                integrated: float | None = float(meter.integrated_loudness(audio))
            except ValueError:
                # pyloudnorm requires at least one analysis block. Short clips
                # are a valid platform boundary, so report the measurement as
                # unavailable rather than padding audio or fabricating a value.
                integrated = None
            try:
                lra: float | None = float(meter.loudness_range(audio))
            except ValueError:
                # LRA needs a longer programme window than short clips provide.
                lra = None
            payload = {"integrated_lufs": integrated, "loudness_range_lu": lra}
            return CapabilityResult(capability_id, payload, measurements=payload)
        if capability_id == "audio.analysis.spectral":
            path = require_source(source_uri)
            import librosa
            import numpy as np
            import soundfile as sf

            audio, rate = sf.read(str(path), dtype="float32", always_2d=False)
            if getattr(audio, "ndim", 1) > 1:
                audio = np.mean(audio, axis=1)
            hop = int(params.get("hop_length", 512))
            centroid = librosa.feature.spectral_centroid(y=audio, sr=rate, hop_length=hop)[0]
            bandwidth = librosa.feature.spectral_bandwidth(y=audio, sr=rate, hop_length=hop)[0]
            rolloff = librosa.feature.spectral_rolloff(y=audio, sr=rate, hop_length=hop)[0]
            rms = librosa.feature.rms(y=audio, hop_length=hop)[0]
            zcr = librosa.feature.zero_crossing_rate(audio, hop_length=hop)[0]
            payload = {
                "sample_rate": int(rate),
                "hop_length": hop,
                "frames": int(len(centroid)),
                "centroid_hz_mean": _finite_mean(centroid),
                "bandwidth_hz_mean": _finite_mean(bandwidth),
                "rolloff_hz_mean": _finite_mean(rolloff),
                "rms_mean": _finite_mean(rms),
                "zero_crossing_rate_mean": _finite_mean(zcr),
            }
            return CapabilityResult(capability_id, payload, measurements=payload)
        if capability_id == "audio.analysis.rhythm":
            path = require_source(source_uri)
            import librosa
            import numpy as np
            import soundfile as sf

            audio, rate = sf.read(str(path), dtype="float32", always_2d=False)
            if getattr(audio, "ndim", 1) > 1:
                audio = np.mean(audio, axis=1)
            onset = librosa.onset.onset_strength(y=audio, sr=rate)
            tempo, beats = librosa.beat.beat_track(y=audio, sr=rate, onset_envelope=onset)
            payload = {
                "tempo_bpm": float(json_scalar(tempo)),
                "beat_count": int(len(beats)),
                "onset_strength_mean": _finite_mean(onset),
            }
            return CapabilityResult(capability_id, payload, measurements=payload)
        if capability_id == "audio.analysis.signal":
            path = require_source(source_uri)
            import numpy as np
            import soundfile as sf

            audio, rate = sf.read(str(path), dtype="float64", always_2d=True)
            peak = float(np.max(np.abs(audio), initial=0.0))
            rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0
            dc = [float(value) for value in np.mean(audio, axis=0)] if audio.size else []
            crest = float(peak / rms) if rms > 0 else 0.0
            phase = None
            if audio.shape[1] >= 2 and audio.shape[0] > 1:
                left = audio[:, 0]
                right = audio[:, 1]
                if np.std(left) > 0 and np.std(right) > 0:
                    phase = float(np.corrcoef(left, right)[0, 1])
            payload = {
                "sample_rate": int(rate),
                "frames": int(audio.shape[0]),
                "channels": int(audio.shape[1]),
                "peak": peak,
                "rms": rms,
                "dc_offset": dc,
                "crest_factor": crest,
                "stereo_correlation": phase,
            }
            return CapabilityResult(capability_id, payload, measurements=payload)
        if capability_id == "audio.pitch.pyin":
            path = require_source(source_uri)
            import librosa
            import numpy as np
            import soundfile as sf

            audio, rate = sf.read(str(path), dtype="float32", always_2d=False)
            if getattr(audio, "ndim", 1) > 1:
                audio = np.mean(audio, axis=1)
            fmin = float(params.get("fmin_hz", librosa.note_to_hz("C2")))
            fmax = float(params.get("fmax_hz", librosa.note_to_hz("C7")))
            if fmin <= 0 or fmax <= fmin:
                raise ValueError("fmin_hz/fmax_hz are invalid")
            f0, voiced, probability = librosa.pyin(audio, fmin=fmin, fmax=fmax, sr=rate)
            voiced_values = f0[np.isfinite(f0)]
            payload = {
                "sample_rate": int(rate),
                "frames": int(len(f0)),
                "voiced_frames": int(np.count_nonzero(voiced)),
                "voiced_ratio": float(np.mean(voiced)) if len(voiced) else 0.0,
                "f0_hz_median": float(np.median(voiced_values)) if voiced_values.size else None,
                "f0_hz_mean": float(np.mean(voiced_values)) if voiced_values.size else None,
                "voicing_probability_mean": float(np.nanmean(probability))
                if len(probability)
                else 0.0,
            }
            return CapabilityResult(capability_id, payload, measurements=payload)
        if capability_id == "audio.resample.soxr":
            # File-to-file wrapper: load via SoundFile, resample via soxr, write via SoundFile.
            path = require_source(source_uri)
            output_uri = params.get("output_uri")
            output_rate = params.get("output_rate")
            if not isinstance(output_uri, str) or not output_uri:
                raise ValueError("output_uri is required for file resampling")
            if not isinstance(output_rate, (int, float)) or output_rate <= 0:
                raise ValueError("output_rate must be positive")
            import soundfile as sf
            import soxr

            audio, input_rate = sf.read(str(path), dtype="float32", always_2d=False)
            quality = str(params.get("quality", "HQ"))
            resampled = soxr.resample(audio, float(input_rate), float(output_rate), quality=quality)
            output = Path(output_uri.removeprefix("file://"))
            output.parent.mkdir(parents=True, exist_ok=True)
            sf.write(str(output), resampled, int(output_rate))
            return CapabilityResult(
                capability_id,
                {
                    "input_rate": int(input_rate),
                    "output_rate": int(output_rate),
                    "quality": quality,
                    "output_uri": str(output),
                },
                artifact_uris=(str(output),),
            )
        raise KeyError(capability_id)


def _state(ok: bool, detail: str) -> Availability:
    return Availability.AVAILABLE if ok else Availability.MISSING_DEPENDENCY


def _finite_mean(values: object) -> float:
    import numpy as np

    value = float(np.nanmean(values))
    return value if math.isfinite(value) else 0.0


__all__ = ["ScientificAudioProvider"]
