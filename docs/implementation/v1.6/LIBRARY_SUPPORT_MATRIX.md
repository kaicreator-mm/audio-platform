# Audio Library / Provider Support Matrix

状态含义：`AVAILABLE` = 当前环境已实际执行；`OPTIONAL` = provider 已实现、安装依赖后可用；
`MODEL` = 还需要 checkpoint/benchmark；`LICENSE` = 许可证决策未做；
`LICENSE_GATED (NOT_ADOPTED)` = 许可证决策已记录为不采纳（证据见对应 LOCAL 任务），default registry 保持 fail-closed。

| Library/tool | Capability | Status | Notes |
|---|---|---|---|
| FFmpeg / FFprobe | probe, transform, EBU R128, gain, filters, compressor, limiter | AVAILABLE | baseline external executable |
| SoundFile | PCM info/read/write | AVAILABLE | lazy provider |
| NumPy | signal arrays / peak / RMS / DC / crest / correlation | AVAILABLE | lazy provider |
| librosa | spectral / rhythm / pYIN pitch baseline | AVAILABLE | pYIN 需在 singing profile 前 benchmark |
| pyloudnorm | integrated LUFS + LRA | AVAILABLE | 不伪装 true peak；短音频 LRA 返回 unknown |
| soxr | high-quality resampling | AVAILABLE | LGPL provider boundary |
| noisereduce | spectral-gate repair | AVAILABLE | 多声道轴方向已回归测试 |
| Torch | tensor primitives | AVAILABLE (CPU here) | model-free |
| Torchaudio | resampling / I/O-related primitives | AVAILABLE (CPU here) | model-free path tested |
| Pedalboard | DSP effects | LICENSE_GATED (NOT_ADOPTED) | PyPI 0.9.25 + upstream LICENSE 均为 GPL-3.0-only；LOCAL-08（run 20260912-2340）记录 NOT_ADOPTED：无 GPL 采纳授权，等价能力（gain/compressor/limiter/filters）已由 FFmpeg AVAILABLE 覆盖；adapter 保留但 default registry 不注册，仅显式 `license_accepted=True` 可执行 |
| Demucs | source separation | MODEL (REQUIRES_MODEL, benchmarked) | LOCAL-09 (run 20260912-2340) CPU benchmark PASS: demucs==4.0.1 + torch 2.4.1+cpu, htdemucs checkpoint `955717e8-8726e21a.th` sha256 `8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4` (MIT code; no separately published weights license); stays `requires_model` — synthetic fixtures only, promotion reserved for governance |
| Basic Pitch | pitch/transcription | MODEL (REQUIRES_MODEL, benchmarked) | LOCAL-10: basic-pitch 0.4.0 (Apache-2.0, icassp_2022 SavedModel bundled, sha256 pinned); note-level, systematic 2400-cent octave error on weakened-fundamental trap; stays `requires_model` |
| TorchCREPE | F0 | MODEL (REQUIRES_MODEL, benchmarked) | LOCAL-10: torchcrepe 0.0.24 (MIT, weights bundled in wheel, full/tiny sha256 pinned); NOT bit-deterministic on CPU (adapter `deterministic=false`); stays `requires_model` |
| all-in-one | music structure | BLOCKED (Windows) / MISSING_DEPENDENCY | LOCAL-11: allin1 1.1.0 (MIT code) uninstallable on Windows — natten has no working Windows build (0.21.7 removed required API; 0.14.6 fails MSVC compile) and madmom needs py<=3.9 + numpy<1.24; librosa 0.11.0 model-free reference segmentation validated instead; `music.structure.allin1` stays MISSING_DEPENDENCY, no auto-promotion |
| Essentia | analysis | LICENSE_GATED (NOT_ADOPTED) | PyPI SPDX `AGPL-3.0-only`（upstream COPYING.txt = AGPLv3；商业双授权未取得）；PyPI 全部 23 个版本 218 个 wheel 中 0 个 Windows wheel，本机 sdist 构建失败（py3.14/py3.12 均失败）；LOCAL-12（run 20260912-2340）记录 NOT_ADOPTED，default registry 保持 LICENSE_GATED 且无 opt-in 开关 |

Provider availability is runtime-discovered. Absence must never silently downgrade to a different algorithm.

Scientific-stack exact versions and licenses for the AVAILABLE rows (LOCAL-07 clean-room, run 20260912-2340):
numpy 2.5.3 (BSD-3), scipy 1.18.1 (BSD-3), soundfile 0.14.0 (BSD-3), librosa 1.0.0/0.11.0 (ISC), pyloudnorm 0.2.0 (MIT), soxr 1.1.0 (LGPL-2.1), noisereduce 3.0.3 (MIT) — full record in `runtime/v1.6-local-evidence/20260912-2340/LOCAL-07/evidence/versions-licenses.json` (hashes in EVIDENCE-INDEX.md).
