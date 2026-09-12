#!/usr/bin/env python3
from __future__ import annotations

import json
import platform
import shutil
import sys
from importlib import metadata

mods = [
    "numpy",
    "scipy",
    "soundfile",
    "librosa",
    "pyloudnorm",
    "soxr",
    "noisereduce",
    "torch",
    "torchaudio",
    "pedalboard",
    "demucs",
    "torchcrepe",
    "basic-pitch",
    "all-in-one",
    "essentia",
]
rows = []
for name in mods:
    try:
        version = metadata.version(name)
        status = "installed"
    except metadata.PackageNotFoundError:
        version = None
        status = "missing"
    rows.append({"package": name, "status": status, "version": version})
print(
    json.dumps(
        {
            "python": sys.version,
            "platform": platform.platform(),
            "ffmpeg": shutil.which("ffmpeg"),
            "ffprobe": shutil.which("ffprobe"),
            "packages": rows,
        },
        indent=2,
    )
)
