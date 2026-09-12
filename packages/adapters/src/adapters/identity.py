"""Authentication boundary for API composition roots.

The platform only needs a verified identity context. Account creation, password
storage and the actual OIDC provider remain outside this package. The HMAC JWT
implementation is a small local verifier for development and gateway tests; a
production deployment can inject an OIDC verifier implementing the same
protocol.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol


class AuthenticationError(ValueError):
    """The request did not contain a valid authenticated identity."""


@dataclass(frozen=True, slots=True)
class Identity:
    """The minimum tenant-scoped identity required by platform APIs."""

    user_id: str
    tenant_id: str
    roles: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        for name in ("user_id", "tenant_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(f"Identity.{name} must be a non-empty string")
        if not isinstance(self.roles, tuple) or not all(
            isinstance(role, str) and role and role.strip() == role for role in self.roles
        ):
            raise ValueError("Identity.roles must be a tuple of non-empty strings")
        if len(self.roles) != len(set(self.roles)):
            raise ValueError("Identity.roles must not contain duplicates")


class Authenticator(Protocol):
    def authenticate(self, authorization: str | None) -> Identity: ...


Clock = Callable[[], float]


class HmacJwtAuthenticator:
    """Strict HS256 JWT verifier with explicit issuer/audience configuration."""

    def __init__(
        self,
        secret: bytes,
        *,
        issuer: str | None = None,
        audience: str | None = None,
        clock: Clock | None = None,
        leeway_seconds: int = 0,
    ) -> None:
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise ValueError("JWT secret must be at least 32 bytes")
        if leeway_seconds < 0:
            raise ValueError("JWT leeway must be non-negative")
        self._secret = secret
        self._issuer = issuer
        self._audience = audience
        self._clock = clock or time.time
        self._leeway = leeway_seconds

    def authenticate(self, authorization: str | None) -> Identity:
        if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
            raise AuthenticationError("Authorization must use a Bearer token")
        token = authorization[7:]
        parts = token.split(".")
        if len(parts) != 3:
            raise AuthenticationError("JWT must contain header, payload and signature")
        header = self._decode_json(parts[0], "JWT header")
        payload = self._decode_json(parts[1], "JWT payload")
        if header.get("alg") != "HS256" or header.get("typ") not in (None, "JWT"):
            raise AuthenticationError("only HS256 JWTs are accepted")
        expected = self._sign(f"{parts[0]}.{parts[1]}".encode("ascii"))
        provided = self._decode_bytes(parts[2], "JWT signature")
        if not hmac.compare_digest(expected, provided):
            raise AuthenticationError("JWT signature is invalid")
        self._validate_claims(payload)
        subject = payload.get("sub")
        tenant = payload.get("tenant_id", payload.get("tenant"))
        roles = payload.get("roles", ())
        if not isinstance(subject, str) or not subject or subject.strip() != subject:
            raise AuthenticationError("JWT sub claim is required")
        if not isinstance(tenant, str) or not tenant or tenant.strip() != tenant:
            raise AuthenticationError("JWT tenant_id claim is required")
        if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
            raise AuthenticationError("JWT roles claim must be a list of strings")
        try:
            return Identity(subject, tenant, tuple(roles))
        except ValueError as exc:
            raise AuthenticationError(str(exc)) from exc

    @classmethod
    def encode_for_testing(
        cls,
        secret: bytes,
        *,
        user_id: str,
        tenant_id: str,
        expires_at: int,
        roles: tuple[str, ...] = (),
        issuer: str | None = None,
        audience: str | None = None,
    ) -> str:
        """Create a token for local tests; production tokens come from an IdP."""
        header = {"alg": "HS256", "typ": "JWT"}
        payload: dict[str, Any] = {
            "sub": user_id,
            "tenant_id": tenant_id,
            "roles": list(roles),
            "exp": expires_at,
        }
        if issuer is not None:
            payload["iss"] = issuer
        if audience is not None:
            payload["aud"] = audience
        encoded_header = cls._encode_json(header)
        encoded_payload = cls._encode_json(payload)
        signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
        signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
        return f"{encoded_header}.{encoded_payload}.{cls._encode_bytes(signature)}"

    def _validate_claims(self, payload: Mapping[str, Any]) -> None:
        now = self._clock()
        exp = payload.get("exp")
        if isinstance(exp, bool) or not isinstance(exp, (int, float)) or exp + self._leeway < now:
            raise AuthenticationError("JWT is expired or has no valid exp claim")
        nbf = payload.get("nbf")
        if nbf is not None and (
            isinstance(nbf, bool) or not isinstance(nbf, (int, float)) or nbf - self._leeway > now
        ):
            raise AuthenticationError("JWT is not yet valid")
        if self._issuer is not None and payload.get("iss") != self._issuer:
            raise AuthenticationError("JWT issuer does not match configuration")
        if self._audience is not None:
            audience = payload.get("aud")
            if isinstance(audience, list):
                valid_audience = self._audience in audience
            else:
                valid_audience = audience == self._audience
            if not valid_audience:
                raise AuthenticationError("JWT audience does not match configuration")

    @staticmethod
    def _decode_json(value: str, name: str) -> Mapping[str, Any]:
        try:
            decoded = json.loads(HmacJwtAuthenticator._decode_bytes(value, name))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AuthenticationError(f"{name} is not valid JSON") from exc
        if not isinstance(decoded, Mapping):
            raise AuthenticationError(f"{name} must be a JSON object")
        return decoded

    @staticmethod
    def _decode_bytes(value: str, name: str) -> bytes:
        try:
            raw = value.encode("ascii")
            padded = raw + b"=" * (-len(raw) % 4)
            return base64.b64decode(padded, altchars=b"-_", validate=True)
        except (UnicodeEncodeError, binascii.Error, ValueError, TypeError) as exc:
            raise AuthenticationError(f"{name} is not valid base64url") from exc

    @staticmethod
    def _encode_json(value: Mapping[str, Any]) -> str:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        return HmacJwtAuthenticator._encode_bytes(raw)

    @staticmethod
    def _encode_bytes(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

    def _sign(self, value: bytes) -> bytes:
        return hmac.new(self._secret, value, hashlib.sha256).digest()
