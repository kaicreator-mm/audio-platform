# Audio Library / Provider Support Matrix

状态含义：`AVAILABLE` = 当前环境已实际执行；`OPTIONAL` = provider 已实现、安装依赖后可用；
`MODEL` = 还需要 checkpoint/benchmark；`LICENSE` = 必须先做许可证决策。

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
| Pedalboard | DSP effects | LICENSE | adapter 可执行但 default registry 不启用；需显式接受 GPL implications |
| Demucs | source separation | MODEL | adapter metadata present; requires model/checkpoint benchmark; upstream maintenance risk |
| Basic Pitch | pitch/transcription | OPTIONAL/MODEL | dependency not installed in current environment |
| TorchCREPE | F0 | OPTIONAL/MODEL | dependency not installed; singing-vocal benchmark required |
| all-in-one | music structure | OPTIONAL/MODEL | dependency/model validation required |
| Essentia | analysis | LICENSE | AGPL/commercial decision required before default/bundled use |

Provider availability is runtime-discovered. Absence must never silently downgrade to a different algorithm.
