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
| Demucs | source separation | MODEL | adapter metadata present; requires model/checkpoint benchmark; upstream maintenance risk |
| Basic Pitch | pitch/transcription | OPTIONAL/MODEL | dependency not installed in current environment |
| TorchCREPE | F0 | OPTIONAL/MODEL | dependency not installed; singing-vocal benchmark required |
| all-in-one | music structure | OPTIONAL/MODEL | dependency/model validation required |
| Essentia | analysis | LICENSE_GATED (NOT_ADOPTED) | PyPI SPDX `AGPL-3.0-only`（upstream COPYING.txt = AGPLv3；商业双授权未取得）；PyPI 全部 23 个版本 218 个 wheel 中 0 个 Windows wheel，本机 sdist 构建失败（py3.14/py3.12 均失败）；LOCAL-12（run 20260912-2340）记录 NOT_ADOPTED，default registry 保持 LICENSE_GATED 且无 opt-in 开关 |

Provider availability is runtime-discovered. Absence must never silently downgrade to a different algorithm.
