"""LOCAL-07 fail-open closure: the noisereduce spectral gate must fail closed.

Two LOCAL-07 findings are closed here:

1. noisereduce 3.0.3 returns all-NaN output for pure-silence input
   (RuntimeWarning: invalid value encountered in divide; out_rms=nan).
   The provider used to write that NaN artifact to disk and report success;
   the capability must instead raise a typed error and never write an
   artifact for non-finite results.
2. noisereduce 3.0.3 on 2D (channels, frames) input attempts enormous
   allocations on the LOCAL-07 machine (measured 98.6 GiB for 5 s stereo,
   1.16 TiB for 60 s stereo -> MemoryError). Per-channel 1D dispatch is the
   recorded working configuration: peak memory stays bounded and finite
   outputs are produced.

Every test skips cleanly when the optional noisereduce/soundfile stack is
absent (it is deliberately not part of the locked dev group).
"""

from __future__ import annotations

import math
import struct
import time
import tracemalloc
import wave
from pathlib import Path

import pytest
from audio_kernel.capabilities import AudioNonFiniteError, AudioTruncationError, Availability
from audio_providers import default_registry
from audio_providers._util import module_status

SAMPLE_RATE = 44100

# Generous traced-memory budget for the multichannel dispatch test. The
# pre-fix 2D dispatch attempted a 98.6 GiB allocation for 5 s stereo
# (LOCAL-07); per-channel 1D dispatch measured far below this budget (see
# runtime/v1.6-local-evidence/20260912-2340/POSTFREEZE-NOISEREDUCE/). The
# bound exists to catch an allocation blow-up, not to pin an exact number.
_PEAK_TRACED_BUDGET_BYTES = 2 * 1024**3
# Generous wall-clock budget for 10 s stereo on a CPU-only runner.
_DURATION_BUDGET_SECONDS = 180.0
# 16-bit PCM quantization step: the provider writes PCM_16 WAV output.
_PCM16_QUANTUM = 2**-15


def _available(registry, capability_id: str) -> bool:
    return registry.describe(capability_id).availability == Availability.AVAILABLE


def _requires_noisereduce(registry) -> None:
    if not _available(registry, "audio.repair.spectral_gate"):
        pytest.skip("noisereduce/soundfile scientific stack unavailable")


def _lcg_noise(state: int) -> float:
    """Deterministic broadband noise in [-1, 1) without numpy (stable LCG)."""
    state = (state * 1103515245 + 12345) % (2**31)
    return state / (2**31) - 0.5


def _sample(index: int, rate: int, *, noise_state: int) -> float:
    t = index / rate
    carrier = 0.35 * math.sin(2 * math.pi * 440.0 * t)
    noise = 0.15 * _lcg_noise(noise_state + index)
    return carrier + noise


def _noisy_tone(
    path: Path, *, rate: int = SAMPLE_RATE, seconds: float = 1.0, channels: int = 1
) -> Path:
    """Write a deterministic noisy tone (carrier + broadband noise) as PCM_16."""
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        chunk: list[bytes] = []
        for index in range(frames):
            for channel in range(channels):
                value = _sample(index, rate, noise_state=7919 * (channel + 1))
                chunk.append(struct.pack("<h", int(32767 * max(-0.9, min(0.9, value)))))
        handle.writeframesraw(b"".join(chunk))
    return path


def test_multichannel_longer_input_completes_with_bounded_memory(tmp_path: Path) -> None:
    """Finding 2: stereo/longer input must not attempt the 2D memory bomb.

    Pre-fix, `y=audio.T` handed noisereduce a 2D array and 5 s stereo alone
    attempted a 98.6 GiB allocation (LOCAL-07). Per-channel 1D dispatch must
    complete 10 s stereo within the generous traced-memory and duration
    budgets above, producing a finite, full-length artifact.
    """
    registry = default_registry()
    _requires_noisereduce(registry)
    import numpy as np
    import soundfile as sf

    seconds = 10.0
    source = _noisy_tone(tmp_path / "stereo.wav", seconds=seconds, channels=2)
    output = tmp_path / "denoised.wav"

    tracemalloc.start()
    started = time.perf_counter()
    result = registry.execute(
        "audio.repair.spectral_gate",
        source_uri=str(source),
        parameters={"output_uri": str(output)},
    )
    elapsed = time.perf_counter() - started
    _, peak_traced = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert output.is_file()
    assert result.artifact_uris == (str(output),)
    written, rate = sf.read(str(output), dtype="float32", always_2d=True)
    assert rate == SAMPLE_RATE
    assert written.shape == (int(SAMPLE_RATE * seconds), 2)
    assert bool(np.isfinite(written).all())
    assert peak_traced < _PEAK_TRACED_BUDGET_BYTES, (
        f"peak traced memory {peak_traced} exceeds budget "
        f"{_PEAK_TRACED_BUDGET_BYTES} (2D dispatch regression?)"
    )
    assert elapsed < _DURATION_BUDGET_SECONDS, f"took {elapsed:.1f}s"


def test_pure_silence_fails_closed_and_writes_no_artifact(tmp_path: Path) -> None:
    """Finding 1: all-NaN output for pure silence must not be written to disk.

    Pre-fix the NaN result of noisereduce on pure silence was passed to
    sf.write and reported as a successful CapabilityResult (LOCAL-07
    fail-open). The provider must raise the typed error naming the failed
    check and the observed problem, and leave no output file behind.
    """
    registry = default_registry()
    _requires_noisereduce(registry)
    import numpy as np
    import soundfile as sf

    source = tmp_path / "silence.wav"
    sf.write(str(source), np.zeros((SAMPLE_RATE,), dtype=np.float32), SAMPLE_RATE)
    output = tmp_path / "denoised.wav"

    with pytest.raises(AudioNonFiniteError, match="non-finite") as excinfo:
        registry.execute(
            "audio.repair.spectral_gate",
            source_uri=str(source),
            parameters={"output_uri": str(output)},
        )

    message = str(excinfo.value)
    assert "NaN" in message
    assert "output" in message
    assert str(source) in message
    assert "no artifact was written" in message
    assert not output.exists()


def test_mono_input_still_matches_direct_library_call(tmp_path: Path) -> None:
    """Behavior preservation: mono output equals the direct 1D library call.

    The recorded working configuration for noisereduce 3.0.3 is a 1D signal
    (LOCAL-07 mono scenario: finite out_rms). The provider must keep
    producing exactly that result, full length and finite.
    """
    registry = default_registry()
    _requires_noisereduce(registry)
    import noisereduce as nr
    import numpy as np
    import soundfile as sf

    seconds = 1.0
    source = _noisy_tone(tmp_path / "mono.wav", seconds=seconds, channels=1)
    output = tmp_path / "denoised.wav"
    result = registry.execute(
        "audio.repair.spectral_gate",
        source_uri=str(source),
        parameters={"output_uri": str(output)},
    )
    assert output.is_file()
    assert int(result.payload["sample_rate"]) == SAMPLE_RATE

    reference, _ = sf.read(str(source), dtype="float32")
    written, _ = sf.read(str(output), dtype="float32")
    direct = nr.reduce_noise(y=reference, sr=SAMPLE_RATE)
    assert written.shape == reference.shape == (int(SAMPLE_RATE * seconds),)
    assert bool(np.isfinite(written).all())
    # Provider output must equal a direct 1D reduce_noise call on the same
    # decoded samples, up to the PCM_16 quantization of the written file.
    np.testing.assert_allclose(written, direct.astype(np.float32), rtol=0, atol=_PCM16_QUANTUM)


def test_truncated_input_still_rejected_through_dispatch_path(tmp_path: Path) -> None:
    """Regression guard: the truncation fix holds through the new dispatch."""
    registry = default_registry()
    _requires_noisereduce(registry)

    source = _noisy_tone(tmp_path / "mono.wav", seconds=1.0, channels=1)
    raw = source.read_bytes()
    truncated = source.with_name("truncated.wav")
    truncated.write_bytes(raw[: len(raw) // 2])
    output = tmp_path / "denoised.wav"

    with pytest.raises(AudioTruncationError, match="truncated"):
        registry.execute(
            "audio.repair.spectral_gate",
            source_uri=str(truncated),
            parameters={"output_uri": str(output)},
        )
    assert not output.exists()


def test_nonfinite_input_fails_closed_before_processing(tmp_path: Path) -> None:
    """Defined behavior: NaN/Inf input samples are rejected, not processed.

    A FLOAT WAV can carry NaN/Inf samples verbatim; gating such input is
    undefined, so the provider must fail closed with a typed error before
    any processing or artifact write.
    """
    registry = default_registry()
    _requires_noisereduce(registry)
    import numpy as np
    import soundfile as sf

    samples = np.zeros((SAMPLE_RATE,), dtype=np.float32)
    samples[10] = np.nan
    samples[20] = np.inf
    source = tmp_path / "nonfinite.wav"
    sf.write(str(source), samples, SAMPLE_RATE, subtype="FLOAT")
    output = tmp_path / "denoised.wav"

    with pytest.raises(AudioNonFiniteError, match="non-finite") as excinfo:
        registry.execute(
            "audio.repair.spectral_gate",
            source_uri=str(source),
            parameters={"output_uri": str(output)},
        )

    message = str(excinfo.value)
    assert "input" in message
    assert "2 of 44100" in message
    assert "NaN/Inf" in message
    assert not output.exists()


def test_nonfinite_error_contract_names_check_and_problem() -> None:
    """Contract: the typed error follows the AudioTruncationError pattern.

    Runs without the optional stack (numpy only): the helper validates that
    the message names the failed check and carries the observed counts.
    """
    if not module_status("numpy")[0]:
        pytest.skip("numpy unavailable")
    import numpy as np
    from audio_providers.repair import _require_finite

    assert (
        _require_finite(np.zeros((3,), dtype=np.float32), source=Path("x.wav"), stage="input")
        is None
    )
    bad = np.array([0.0, np.nan, np.inf], dtype=np.float32)
    with pytest.raises(AudioNonFiniteError) as excinfo:
        _require_finite(bad, source=Path("x.wav"), stage="input")
    assert isinstance(excinfo.value, ValueError)
    message = str(excinfo.value)
    assert "non-finite" in message
    assert "2 of 3" in message
    assert "NaN/Inf" in message
