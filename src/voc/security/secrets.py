"""Secret access (F045).

MVP: secrets come from environment variables, optionally loaded from a git-ignored
.env file. Production: plug a vault/secret-manager into `SecretProvider` so per-tenant
OAuth tokens never live in files. Secret values are never logged or put in URLs.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol


class MissingSecret(KeyError):
    pass


class SecretProvider(Protocol):
    def get(self, name: str, tenant: str | None = None) -> str | None: ...


class EnvSecretProvider:
    """Looks up VOC_<TENANT>_<NAME> first, then <NAME>."""

    def get(self, name: str, tenant: str | None = None) -> str | None:
        if tenant:
            value = os.getenv(f"VOC_{tenant.upper()}_{name}")
            if value:
                return value
        return os.getenv(name) or None


_provider: SecretProvider = EnvSecretProvider()


def set_provider(provider: SecretProvider) -> None:
    global _provider
    _provider = provider


def secret(name: str, tenant: str | None = None, required: bool = True) -> str | None:
    value = _provider.get(name, tenant)
    if required and not value:
        raise MissingSecret(f"missing setting {name}" + (f" for tenant {tenant}" if tenant else ""))
    return value


def load_dotenv(path: str | os.PathLike | None = None) -> None:
    """Minimal .env loader (same rules as the starter script). Existing env wins."""
    candidates = [Path(path)] if path else [Path.cwd() / ".env", Path(__file__).resolve().parents[3] / ".env"]
    for p in candidates:
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip("\"'"))
            return
