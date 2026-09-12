"""Qualified names: open, namespaced vocabulary.

The boundary test caught music words in the platform by blacklist -- and the
blacklist missed NOTES, PERFORMANCE_IMPORT, DIAGNOSIS and ORDER, which sat in
core enums the whole time. Guessing which English words are musical is not a
strategy.

Asset roles already used an open namespaced vocabulary. The same treatment now
applies to operation, activity and artifact types: core only knows a
QualifiedName; verticals declare what the names mean. No enum to extend, no
blacklist to keep current.
"""

from __future__ import annotations

import re

_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")

_REGISTERED: dict[str, str] = {}


class InvalidQualifiedName(ValueError):
    pass


class UnregisteredName(KeyError):
    pass


def qualified(name: str) -> str:
    if not _PATTERN.match(name):
        raise InvalidQualifiedName(
            f"{name!r} must be a dotted lowercase namespace, e.g. 'music.transform.mix'"
        )
    return name


def declare(name: str, description: str = "") -> str:
    """Verticals declare their vocabulary at import time."""
    _REGISTERED[qualified(name)] = description
    return name


def require_registered(name: str) -> str:
    if name not in _REGISTERED:
        raise UnregisteredName(
            f"{name!r} is not declared. A vertical must declare() it at import "
            f"time; core ships no domain vocabulary."
        )
    return name


def registered() -> dict[str, str]:
    return dict(_REGISTERED)


# The only names core itself needs: everything media has, regardless of domain.
GENERIC_TRANSFORM = declare("media.transform.generic", "opaque transform")
GENERIC_ACTIVITY = declare("media.activity.generic", "opaque non-producing activity")
ARTIFACT_FINGERPRINT = declare("media.artifact.fingerprint", "comparable feature record")
