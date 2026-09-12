"""Bearer token verification and role dependencies."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


@dataclass(frozen=True, slots=True)
class OperatorIdentity:
    operator_id: str
    role: str
    credential_fingerprint: str


class Unauthenticated(ValueError):
    pass


_bearer_scheme = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


class TokenVerifier:
    """Verify random bearer tokens against hashes owned by the host.

    A development token can be supplied explicitly with
    `AUDIO_PLATFORM_DEV_TOKEN`; it is hashed immediately and never retained in
    a response or log record.  Production/internal deployments should use the
    external hash file instead.
    """

    def __init__(
        self, repository: object, *, hashes_file: Path | None = None, dev_token: str | None = None
    ) -> None:
        self.repository = repository
        self.hashes_file = hashes_file
        self._dev_hash = hashlib.sha256(dev_token.encode()).hexdigest() if dev_token else None
        self._hashes: dict[str, str] = {}
        if hashes_file is not None and hashes_file.is_file():
            self._hashes = self._load_hashes(hashes_file)

    @staticmethod
    def _load_hashes(path: Path) -> dict[str, str]:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise Unauthenticated("operator token source is unavailable") from exc
        if not isinstance(value, dict):
            raise Unauthenticated("operator token source is invalid")
        return {
            str(key).lower(): str(item)
            for key, item in value.items()
            if isinstance(key, str) and isinstance(item, str)
        }

    def verify(self, raw_token: str | None) -> OperatorIdentity:
        if not isinstance(raw_token, str) or not raw_token or len(raw_token) < 32:
            raise Unauthenticated("bearer token is missing or invalid")
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        operator_id = self._hashes.get(token_hash)
        if (
            operator_id is None
            and self._dev_hash is not None
            and hmac.compare_digest(token_hash, self._dev_hash)
        ):
            operator_id = "operator_local"
        if operator_id is None:
            raise Unauthenticated("bearer token is missing or invalid")
        lookup = getattr(self.repository, "get_operator", None)
        operator = cast(Mapping[str, Any] | None, lookup(operator_id)) if callable(lookup) else None
        if not operator or operator.get("disabled"):
            raise Unauthenticated("bearer token is missing or invalid")
        role = operator.get("role")
        if not isinstance(role, str):
            raise Unauthenticated("operator identity is invalid")
        return OperatorIdentity(operator_id, role, token_hash[:16])


def _identity_from_request(request: Request, authorization: str | None) -> OperatorIdentity:
    verifier: TokenVerifier = request.app.state.container.verifier
    if not isinstance(authorization, str):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthenticated", "message": "Bearer token required"},
        )
    scheme, separator, raw_token = authorization.partition(" ")
    # HTTP authentication schemes are case-insensitive.  FastAPI's HTTPBearer
    # intentionally accepts e.g. ``bearer`` and preserves the caller's casing
    # in ``credentials.scheme``; rejecting it here would make our second-stage
    # verifier stricter than the transport parser.
    if not separator or scheme.casefold() != "bearer" or not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthenticated", "message": "Bearer token required"},
        )
    try:
        identity = verifier.verify(raw_token)
    except Unauthenticated as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthenticated", "message": str(exc)},
        ) from exc
    request.state.identity = identity
    return identity


def current_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> OperatorIdentity:
    authorization = (
        f"{credentials.scheme} {credentials.credentials}" if credentials is not None else None
    )
    return _identity_from_request(request, authorization)


def require_roles(*roles: str) -> Callable[..., OperatorIdentity]:
    allowed = set(roles)

    def dependency(identity: OperatorIdentity = Depends(current_identity)) -> OperatorIdentity:
        if identity.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "forbidden", "message": "operator role is not allowed"},
            )
        return identity

    return dependency
