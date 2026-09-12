"""Source separation: mechanism only.

NO profile names are defined here. Not `vocal_clean`, and emphatically not
`dialogue_isolation` -- there is no dubbing vertical, so shipping a role for it
would violate "platform is extracted, not designed".

Verticals register their own profiles; see verticals/burmese_music/profiles.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .registry import ProfileRegistry, ProviderBinding

separation_registry: ProfileRegistry[Separator] = ProfileRegistry("separation")


@dataclass(frozen=True, slots=True)
class SeparationResult:
    stems: dict[str, str]  # stem name -> asset uri
    producer: str
    checkpoint: str


class Separator(Protocol):
    def separate(self, canonical_uri: str, binding: ProviderBinding) -> SeparationResult: ...
