"""Entrypoint: MixStudio controlled audio worker (stdin JSON -> stdout JSON)."""

from __future__ import annotations

from audio_worker.entry import main

if __name__ == "__main__":
    raise SystemExit(main())
