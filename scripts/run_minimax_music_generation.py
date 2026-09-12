"""Run one explicit MiniMax Music Generation request.

The API key is read from the selected provider's environment variable. The
generated audio is written to the ignored runtime directory and no key or
request headers are logged. This command is intentionally separate from the
gated application generation job; it is an operator smoke test, not a
rights/evaluation pass.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from adapters.generation.base import GenerationRequest
from adapters.generation.minimax import MiniMaxError, MiniMaxMusicProvider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prompt",
        default="Burmese folk song, warm acoustic guitar, gentle traditional melody",
    )
    parser.add_argument(
        "--lyrics",
        default="[Verse]\nမင်္ဂလာပါ\nညနေခင်းလေးမှာ သီချင်းဆိုမယ်\n[Chorus]\nနှလုံးသားထဲက မေတ္တာသံ",
    )
    parser.add_argument("--model", help="provider model id (defaults per backend)")
    parser.add_argument(
        "--provider",
        choices=("tencent", "gmi"),
        help="backend to use; defaults to GMI when its key is configured",
    )
    parser.add_argument("--output-dir", type=Path, default=Path("runtime/generated/minimax"))
    args = parser.parse_args()

    try:
        provider = MiniMaxMusicProvider.from_env(provider=args.provider, output_dir=args.output_dir)
        parameters = {"lyrics": args.lyrics}
        if args.model:
            parameters["model"] = args.model
        result = provider.generate(GenerationRequest(prompt=args.prompt, parameters=parameters))
    except MiniMaxError as exc:
        print(json.dumps({"provider": "minimax", "status": "failed", "error": str(exc)}))
        return 1
    asset = result.candidates[0].assets[0]
    print(
        json.dumps(
            {
                "provider": result.provenance.provider,
                "model": result.provenance.provider_model,
                "request_id": result.provenance.request_id,
                "asset_uri": asset.uri,
                "content_hash": asset.content_hash,
                "sample_rate": asset.sample_rate,
                "duration_samples": asset.duration_samples,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
