"""API-key authentication with tenant scoping and roles (F046, F047 MVP version).

Keys are configured as VOC_API_KEYS="key:tenant:role,...". Replace with OIDC
(Auth0/Keycloak) for the pilot; the `Principal` contract stays the same.
"""
from __future__ import annotations

import hmac
import os
from dataclasses import dataclass

ROLES = ("viewer", "analyst", "admin")


@dataclass(frozen=True)
class Principal:
    tenant_id: str
    role: str

    def can(self, needed: str) -> bool:
        return ROLES.index(self.role) >= ROLES.index(needed)


def _keys() -> dict[str, Principal]:
    out: dict[str, Principal] = {}
    for item in filter(None, (os.getenv("VOC_API_KEYS") or "").split(",")):
        parts = item.strip().split(":")
        if len(parts) == 3 and parts[2] in ROLES:
            out[parts[0]] = Principal(parts[1], parts[2])
    return out


def authenticate(api_key: str | None) -> Principal | None:
    if not api_key:
        return None
    for key, principal in _keys().items():
        if hmac.compare_digest(key, api_key):
            return principal
    return None
