from __future__ import annotations

import hashlib
from collections.abc import Mapping

import pytest
from adapters.generation.base import GenerationRequest
from adapters.generation.minimax import MiniMaxError, MiniMaxMusicProvider


def test_minimax_generation_decodes_hex_and_records_provenance(tmp_path) -> None:
    audio = b"fake-mp3-bytes"
    calls: list[Mapping[str, object]] = []

    def request(payload: Mapping[str, object]) -> Mapping[str, object]:
        calls.append(payload)
        return {
            "data": {"audio": audio.hex()},
            "trace_id": "trace-1",
            "extra_info": {"music_duration": 2000, "music_sample_rate": 44100},
            "base_resp": {"status_code": 0, "status_msg": "success"},
        }

    provider = MiniMaxMusicProvider("test-key", output_dir=tmp_path, request_fn=request)
    result = provider.generate(
        GenerationRequest(
            prompt="Burmese folk ballad, warm acoustic guitar",
            parameters={"lyrics": "[Verse]\nမင်္ဂလာပါ", "is_instrumental": False},
        )
    )

    asset = result.candidates[0].asset_for("audio.master")
    assert asset is not None
    assert asset.content_hash == hashlib.sha256(audio).hexdigest()
    assert asset.sample_rate == 44100
    assert asset.duration_samples == 88200
    assert asset.uri.startswith("file://")
    assert calls[0]["model"] == "minimax-music-v2.6"
    assert calls[0]["output_format"] == "hex"
    assert result.provenance.provider == "minimax"
    assert result.provenance.request_id == "trace-1"


def test_minimax_rejects_provider_error(tmp_path) -> None:
    def request(_: Mapping[str, object]) -> Mapping[str, object]:
        return {"base_resp": {"status_code": 1001, "status_msg": "quota exceeded"}}

    provider = MiniMaxMusicProvider("test-key", output_dir=tmp_path, request_fn=request)
    with pytest.raises(MiniMaxError, match="quota exceeded"):
        provider.generate(GenerationRequest(prompt="instrumental Burmese saung melody"))


def test_minimax_from_env_requires_key(monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("TENCENT_MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("GMI_MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("MINIMAX_PROVIDER", raising=False)
    with pytest.raises(MiniMaxError, match="GMI_MINIMAX_API_KEY"):
        MiniMaxMusicProvider.from_env()


def test_minimax_from_env_defaults_to_gmi_when_both_keys_exist(monkeypatch) -> None:
    monkeypatch.setenv("TENCENT_MINIMAX_API_KEY", "tencent-test")
    monkeypatch.setenv("GMI_MINIMAX_API_KEY", "gmi-test")
    monkeypatch.delenv("MINIMAX_PROVIDER", raising=False)
    provider = MiniMaxMusicProvider.from_env()
    assert provider._provider == "gmi"  # noqa: SLF001 - selection contract test


def test_minimax_from_env_allows_explicit_tencent_override(monkeypatch) -> None:
    monkeypatch.setenv("TENCENT_MINIMAX_API_KEY", "tencent-test")
    monkeypatch.setenv("GMI_MINIMAX_API_KEY", "gmi-test")
    monkeypatch.delenv("MINIMAX_PROVIDER", raising=False)
    provider = MiniMaxMusicProvider.from_env(provider="tencent")
    assert provider._provider == "tencent"  # noqa: SLF001 - selection contract test


def test_gmi_generation_polls_and_downloads_audio(tmp_path, monkeypatch) -> None:
    calls: list[Mapping[str, object]] = []

    def request(payload: Mapping[str, object]) -> Mapping[str, object]:
        calls.append(payload)
        return {"request_id": "gmi-1", "status": "dispatched"}

    def poll(request_id: str) -> dict[str, object]:
        assert request_id == "gmi-1"
        return {
            "request_id": request_id,
            "status": "success",
            "outcome": {"audio_url": "https://storage.example/song.mp3"},
        }

    provider = MiniMaxMusicProvider(
        "gmi-test",
        provider="gmi",
        output_dir=tmp_path,
        timeout_seconds=1,
        request_fn=request,
        poll_fn=poll,
        download_fn=lambda url: b"gmi-audio" if url.endswith("song.mp3") else b"",
    )
    monkeypatch.setenv("GMI_MINIMAX_POLL_INTERVAL_SECONDS", "0.1")
    result = provider.generate(
        GenerationRequest(
            prompt="Burmese folk melody",
            parameters={"lyrics": "[Verse]\nမင်္ဂလာပါ"},
        )
    )

    assert calls[0]["model"] == "minimax-music-3.0"
    assert calls[0]["payload"]["sample_rate"] == 44_100  # type: ignore[index]
    assert result.provenance.provider_model == "minimax-music-3.0"
    assert result.provenance.request_id == "gmi-1"
    assert result.candidates[0].assets[0].content_hash == hashlib.sha256(b"gmi-audio").hexdigest()
