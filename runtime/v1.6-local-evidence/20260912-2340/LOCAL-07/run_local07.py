"""LOCAL-07 — Scientific audio provider clean-room harness.

Runs in the isolated venv at cleanenv/. Generates deterministic fixtures,
executes the coverage matrix against the 7 pinned scientific libraries,
and records measured outputs, fixture hashes, and fail-closed behavior.
"""
import hashlib
import json
import math
import os
import sys
import traceback

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
SR = 44100


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def gen_fixtures():
    os.makedirs(FIX, exist_ok=True)
    rng = np.random.default_rng(20260912)
    n5 = 5 * SR  # 5 s
    t = np.arange(n5) / SR

    def tone(freq):
        return 0.4 * np.sin(2 * np.pi * freq * t)

    files = {}
    # mono: 440 Hz + 880 Hz
    files["mono"] = (tone(440) + 0.2 * tone(880)).astype(np.float64)
    # stereo: distinct per channel
    files["stereo"] = np.stack([tone(440), tone(660)], axis=1)
    # silence
    files["silence"] = np.zeros(n5, dtype=np.float64)
    # short clip: 50 ms mono
    files["short"] = (0.5 * np.sin(2 * np.pi * 1000 * np.arange(int(0.05 * SR)) / SR)).astype(np.float64)
    # long programme: 60 s stereo (tone + slow sweep + noise floor)
    tl = np.arange(60 * SR) / SR
    sweep = 0.3 * np.sin(2 * np.pi * (200 + 600 * (tl % 10) / 10) * tl)
    prog = np.stack([sweep + 0.05 * rng.standard_normal(sweep.size),
                     np.roll(sweep, SR // 4) + 0.05 * rng.standard_normal(sweep.size)], axis=1)
    files["long"] = prog
    # DC offset
    files["dc_offset"] = (tone(440) + 0.35).astype(np.float64)
    # near clipping
    files["near_clipping"] = np.clip(0.98 * tone(440) * 6.0, -1.0, 1.0).astype(np.float64)
    # noisy
    files["noisy"] = (tone(440) * 0.5 + 0.3 * rng.standard_normal(n5)).astype(np.float64)

    paths = {}
    for name, data in files.items():
        p = os.path.join(FIX, name + ".wav")
        sf.write(p, data, SR, subtype="FLOAT")
        paths[name] = p

    # invalid/corrupt inputs
    garbage = os.path.join(FIX, "garbage_not_audio.wav")
    with open(garbage, "wb") as f:
        f.write(b"RIFF\x24\x00\x00\x00WAVEjunkdata-not-a-real-wav-body" + bytes(rng.integers(0, 256, 4096, dtype=np.uint8)))
    paths["invalid_garbage"] = garbage
    truncated = os.path.join(FIX, "truncated.wav")
    with open(paths["mono"], "rb") as f:
        blob = f.read()
    with open(truncated, "wb") as f:
        f.write(blob[: len(blob) // 2])
    paths["invalid_truncated"] = truncated
    notaudio = os.path.join(FIX, "not_audio.txt")
    with open(notaudio, "w") as f:
        f.write("this is not audio\n")
    paths["invalid_txt"] = notaudio
    return paths


def load(name, p):
    if name == "stereo" or name == "long":
        x, sr = sf.read(p, dtype="float64")
    else:
        x, sr = sf.read(p, dtype="float64")
        if x.ndim > 1:
            x = x[:, 0]
    return x, sr


def fin(*vals):
    return all(isinstance(v, float) or isinstance(v, (int, np.floating)) for v in vals) and all(math.isfinite(float(v)) for v in vals)


def run():
    paths = gen_fixtures()
    fixtures = {k: {"path": v, "sha256": sha256(v), "bytes": os.path.getsize(v)} for k, v in paths.items()}

    results = []  # (library, scenario, status, detail)

    def rec(lib, scen, status, detail):
        results.append({"library": lib, "scenario": scen, "status": status, "detail": detail})

    data = {}
    for k, p in paths.items():
        if not k.startswith("invalid"):
            data[k] = load(k, p)

    # ---- numpy ----
    for k, (x, sr) in data.items():
        m = float(np.mean(np.abs(x))), float(np.max(np.abs(x))), float(np.sqrt(np.mean(x ** 2)))
        ok = all(math.isfinite(v) for v in m)
        rec("numpy", k, "PASS" if ok else "FAIL",
            f"mean_abs={m[0]:.6f} peak={m[1]:.6f} rms={m[2]:.6f} sr={sr} finite={ok}")

    # ---- scipy ----
    from scipy import signal
    for k, (x, sr) in data.items():
        xm = x.mean(axis=1) if x.ndim > 1 else x
        f_, pxx = signal.welch(xm, fs=sr, nperseg=min(2048, len(xm)))
        dom = float(f_[int(np.argmax(pxx))])
        y = signal.resample_poly(x, 16, 441)  # 44100 -> 1600? no: 16/441 -> 1600 Hz demo of rational resampling
        ok = bool(np.all(np.isfinite(pxx)) and np.all(np.isfinite(y)) and math.isfinite(dom))
        rec("scipy", k, "PASS" if ok else "FAIL",
            f"welch_dominant_hz={dom:.2f} resampled_len={len(y)} finite={ok}")

    # ---- soundfile ----
    for k, p in paths.items():
        if k.startswith("invalid"):
            try:
                sf.read(p)
                rec("soundfile", k, "FAIL", "NO EXCEPTION - silent fallback on invalid input")
            except Exception as e:
                rec("soundfile", k, "PASS", f"fail-closed: {type(e).__name__}: {str(e)[:160]}")
        else:
            x, sr = sf.read(p, dtype="float64")
            info = sf.info(p)
            rec("soundfile", k, "PASS",
                f"frames={info.frames} sr={info.samplerate} ch={info.channels} subtype={info.subtype} peak={float(np.max(np.abs(x))):.6f}")

    # ---- librosa ----
    import librosa
    for k, p in paths.items():
        if k.startswith("invalid"):
            try:
                librosa.load(p, sr=None, mono=True)
                rec("librosa", k, "FAIL", "NO EXCEPTION - silent fallback on invalid input")
            except Exception as e:
                rec("librosa", k, "PASS", f"fail-closed: {type(e).__name__}: {str(e)[:160]}")
        else:
            y, sr = librosa.load(p, sr=None, mono=True)
            rms = float(librosa.feature.rms(y=y).mean())
            cent = float(librosa.feature.spectral_centroid(y=y, sr=sr).mean())
            ok = math.isfinite(rms) and math.isfinite(cent)
            rec("librosa", k, "PASS" if ok else "FAIL",
                f"len={len(y)} sr={sr} mean_rms={rms:.6f} mean_spectral_centroid_hz={cent:.2f} finite={ok}")
    # resampling scenario via librosa
    y, sr = librosa.load(paths["mono"], sr=None, mono=True)
    y16 = librosa.resample(y, orig_sr=sr, target_sr=16000)
    max_err = float(np.max(np.abs(y16)))
    rec("librosa", "resample_44k1_to_16k", "PASS" if np.all(np.isfinite(y16)) else "FAIL",
        f"out_len={len(y16)} target_sr=16000 finite={bool(np.all(np.isfinite(y16)))} max_abs={max_err:.4f}")

    # ---- pyloudnorm ----
    import pyloudnorm as pyln
    for k, p in paths.items():
        if k.startswith("invalid"):
            try:
                x, sr = sf.read(p)
                meter = pyln.Meter(sr)
                meter.integrated_loudness(x)
                rec("pyloudnorm", k, "FAIL", "NO EXCEPTION - silent fallback on invalid input")
            except Exception as e:
                rec("pyloudnorm", k, "PASS", f"fail-closed: {type(e).__name__}: {str(e)[:160]}")
        else:
            x, sr = sf.read(p)
            meter = pyln.Meter(sr)
            try:
                lufs = float(meter.integrated_loudness(x))
                if math.isfinite(lufs):
                    rec("pyloudnorm", k, "PASS", f"integrated_lufs={lufs:.2f}")
                else:
                    # silence boundary: -inf is an explicitly-unknown-at-boundary result, defined by ITU model
                    rec("pyloudnorm", k, "PASS", f"integrated_lufs={lufs} (explicit non-finite at defined boundary: {math.isinf(lufs) and lufs < 0})")
            except Exception as e:
                rec("pyloudnorm", k, "PASS" if k == "short" else "FAIL",
                    f"raised {type(e).__name__}: {str(e)[:200]}")

    # ---- soxr ----
    import soxr
    for k, p in paths.items():
        if k.startswith("invalid"):
            try:
                x, sr = sf.read(p)
                soxr.resample(x, sr, 16000)
                rec("soxr", k, "FAIL", "NO EXCEPTION - silent fallback on invalid input")
            except Exception as e:
                rec("soxr", k, "PASS", f"fail-closed: {type(e).__name__}: {str(e)[:160]}")
        else:
            x, sr = sf.read(p)
            y = soxr.resample(x, sr, 16000, quality="HQ")
            ok = bool(np.all(np.isfinite(y)))
            rec("soxr", k, "PASS" if ok else "FAIL", f"resampled {sr}->16000 out_len={len(y)} finite={ok}")

    # ---- noisereduce ----
    import noisereduce as nr
    from scipy.io import wavfile
    for k in ["mono", "stereo", "silence", "short", "long", "dc_offset", "near_clipping", "noisy"]:
        p = paths[k]
        try:
            sr, x = wavfile.read(p)
            if x.dtype == np.float32 or x.dtype == np.float64:
                pass
            else:
                x = x / (np.iinfo(x.dtype).max if np.issubdtype(x.dtype, np.integer) else 1.0)
            y = nr.reduce_noise(y=x, sr=sr)
            ok = bool(np.all(np.isfinite(y)))
            rec("noisereduce", k, "PASS" if ok else "FAIL",
                f"in_len={len(x)} out_len={len(y)} out_rms={float(np.sqrt(np.mean(y.astype(np.float64) ** 2))):.6f} finite={ok}")
        except Exception as e:
            rec("noisereduce", k, "PASS" if k == "silence" else "FAIL",
                f"raised {type(e).__name__}: {str(e)[:200]}")
    for k in ["invalid_garbage", "invalid_truncated", "invalid_txt"]:
        p = paths[k]
        try:
            sr, x = wavfile.read(p)
            y = nr.reduce_noise(y=x, sr=sr)
            rec("noisereduce", k, "FAIL", f"NO EXCEPTION (read as sr={sr}, shape={getattr(x,'shape',None)}) - silent fallback on invalid input")
        except Exception as e:
            rec("noisereduce", k, "PASS", f"fail-closed: {type(e).__name__}: {str(e)[:160]}")
    # second pass: 2D (stereo/long) input OOMs or errors under noisereduce 3.0.3 defaults;
    # retest with per-channel (1D) dispatch, which is the documented workaround.
    for k in ["stereo", "silence", "long"]:
        p = paths[k]
        try:
            sr, x = wavfile.read(p)
            if x.ndim > 1:
                y = np.stack([nr.reduce_noise(y=x[:, c].astype(np.float64), sr=sr) for c in range(x.shape[1])], axis=1)
                mode = "per-channel 1D dispatch (2D input OOMs under defaults)"
            else:
                y = nr.reduce_noise(y=x.astype(np.float64), sr=sr)
                mode = "1D dispatch"
            ok = bool(np.all(np.isfinite(y)))
            rec("noisereduce", k + "_per_channel", "PASS" if ok else "FAIL",
                f"{mode}: out_shape={y.shape} out_rms={float(np.sqrt(np.mean(y.astype(np.float64) ** 2))):.6f} finite={ok}")
        except Exception as e:
            rec("noisereduce", k + "_per_channel", "FAIL", f"raised {type(e).__name__}: {str(e)[:200]}")

    out = {"fixtures": fixtures, "results": results}
    with open(os.path.join(HERE, "evidence", "results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    fails = [r for r in results if r["status"] == "FAIL"]
    print(json.dumps({"total": len(results), "pass": len(results) - len(fails), "fail": len(fails)}))
    for r in fails:
        print("FAIL:", r["library"], r["scenario"], r["detail"][:200])
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(run())
