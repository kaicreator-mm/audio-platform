"""Mechanical floor for durable, non-secret evidence locators.

The validator deliberately returns ``str`` rather than introducing a serialized
wrapper type. References participate in existing JSON/hash schemas as strings;
this module centralizes the policy that those strings must satisfy.
"""

from __future__ import annotations

from urllib.parse import urlsplit


def durable_reference(value: object, name: str = "reference") -> str:
    """Validate a repository-relative POSIX path or stable URI.

    Query strings, fragments and user-info are rejected because they are common
    carriers for expiring signatures and credentials. This is a mechanical
    minimum; callers must still avoid placing a secret in an ordinary path.
    """
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{name} must be a non-empty reference without surrounding whitespace")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError(f"{name} must not contain control characters")
    if "\\" in value:
        raise ValueError(f"{name} must use POSIX separators")
    if value.startswith("/") or (len(value) >= 2 and value[1] == ":"):
        raise ValueError(f"{name} must not be an absolute filesystem path")

    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise ValueError(f"{name} is not a valid URI or relative path: {exc}") from exc
    if parsed.query or parsed.fragment:
        raise ValueError(f"{name} must not contain a query string or fragment")
    if parsed.scheme:
        if parsed.scheme.casefold() == "file":
            raise ValueError(f"{name} must not be a host-specific file URI")
        try:
            has_user_info = parsed.username is not None or parsed.password is not None
        except ValueError as exc:
            raise ValueError(f"{name} is not a valid URI: {exc}") from exc
        if has_user_info:
            raise ValueError(f"{name} must not contain URI user-info or credentials")
        if "://" in value and not parsed.netloc:
            raise ValueError(f"{name} URI must include an authority")
        if not parsed.netloc and not parsed.path:
            raise ValueError(f"{name} URI must identify a resource")
        return value

    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError(f"{name} must be a normalized repository-relative POSIX path")
    return value
