"""Profile catalogue and vocabulary for this vertical.

Mechanism lives in the platform; the NAMES live here. Every binding must cite
the /eval run that justified it -- a checkpoint chosen without one is an opinion.
"""

from __future__ import annotations

from audio_kernel import (
    PENDING_BENCHMARK,
    ProviderBinding,
    alignment_registry,
    f0_registry,
    separation_registry,
)
from media_core import declare, register_role

# -- asset roles --------------------------------------------------------------

MASTER = "audio.master"
PREVIEW = "audio.preview"
VOCAL_LEAD = register_role("music.vocal.lead")
VOCAL_BACKING = register_role("music.vocal.backing")
GUIDE_VOCAL = register_role("music.guide_vocal")
STEM_DRUMS = register_role("music.stem.drums")
STEM_BASS = register_role("music.stem.bass")
STEM_OTHER = register_role("music.stem.other")
MIDI = register_role("music.midi")
LYRICS = register_role("burmese_music.lyrics")
SKELETON = register_role("burmese_music.skeleton")

# -- operation / activity vocabulary -----------------------------------------

T_MIX = declare("music.transform.mix")
T_MASTER = declare("music.transform.master")
T_GENERATE = declare("music.transform.generate")
T_SEPARATE_REMIX = declare("music.transform.separate_remix")
T_PERFORMANCE_IMPORT = declare("music.transform.performance_import")
A_DIAGNOSIS = declare("music.activity.diagnosis")
A_SUGGESTION = declare("music.activity.suggestion")
A_QC = declare("music.activity.qc")
A_ORDER = declare("music.activity.order")
ARTIFACT_NOTES = declare("music.artifact.notes")
ARTIFACT_F0 = declare("music.artifact.f0")
ARTIFACT_STEMS = declare("music.artifact.demixed_stems")
ARTIFACT_ALIGNMENT = declare("burmese_music.artifact.alignment")

# -- profile bindings ---------------------------------------------------------

PENDING = PENDING_BENCHMARK

for _p in ("fast_4stem", "quality_4stem", "vocal_clean", "analysis_compatible"):
    separation_registry.register(
        ProviderBinding(profile=_p, implementation=PENDING, checkpoint=PENDING)
    )
f0_registry.register(ProviderBinding("sung_voice", PENDING, PENDING))
alignment_registry.register(ProviderBinding("burmese_sung", PENDING, PENDING))


def unresolved_profiles() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name, reg in (
        ("separation", separation_registry),
        ("f0", f0_registry),
        ("alignment", alignment_registry),
    ):
        pending = [p for p in sorted(reg.profiles()) if reg.resolve(p).checkpoint == PENDING]
        if pending:
            out[name] = pending
    return out
