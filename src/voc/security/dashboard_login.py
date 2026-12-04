"""Who may see the Dash dashboard: login, public mode, visible tenants, LLM use.

Login: set VOC_DASHBOARD_USER and VOC_DASHBOARD_PASSWORD (HTTP Basic). On a public host (Render
sets RENDER=true, or VOC_DASHBOARD_REQUIRE_LOGIN=1) the dashboard refuses to start without a
password, unless public viewing is chosen explicitly with VOC_DASHBOARD_PUBLIC=1.

Public mode (VOC_DASHBOARD_PUBLIC=1): anyone with the URL can view, so
  - only tenants listed in VOC_DASHBOARD_TENANTS are shown (default: the synthetic "demo"), and
    requests for any other tenant are refused on the server;
  - the LLM summaries are off (visitors would spend your API credits) unless VOC_DASHBOARD_LLM=1.
/healthz stays open for the platform's probe. Per-user accounts (OIDC) are a later step.
"""
from __future__ import annotations

import hmac
import os

from flask import Flask, Response, request

OPEN_PATHS = {"/healthz"}


class LoginNotConfigured(RuntimeError):
    pass


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")


def is_public() -> bool:
    return _flag("VOC_DASHBOARD_PUBLIC")


def visible_tenants() -> set[str] | None:
    """Tenant ids the dashboard may show; None means all (private dashboards only)."""
    raw = os.getenv("VOC_DASHBOARD_TENANTS", "")
    ids = {t.strip() for t in raw.split(",") if t.strip()}
    if ids:
        return ids
    return {"demo"} if is_public() else None


def tenant_visible(tenant_id: str | None) -> bool:
    allowed = visible_tenants()
    return bool(tenant_id) and (allowed is None or tenant_id in allowed)


def llm_allowed() -> bool:
    return not is_public() or _flag("VOC_DASHBOARD_LLM")


def login_required() -> bool:
    return os.getenv("RENDER", "").lower() == "true" or os.getenv("VOC_DASHBOARD_REQUIRE_LOGIN") == "1"


def protect(server: Flask) -> bool:
    """Install Basic auth on the Flask server. Returns True if a login is active."""
    user = os.getenv("VOC_DASHBOARD_USER", "admin")
    password = os.getenv("VOC_DASHBOARD_PASSWORD", "")

    @server.route("/healthz")
    def healthz():
        return {"status": "ok"}

    if is_public():
        return False
    if not password:
        if login_required():
            raise LoginNotConfigured("Set VOC_DASHBOARD_PASSWORD, or VOC_DASHBOARD_PUBLIC=1 for open viewing")
        return False
    if len(password) < 12:
        raise LoginNotConfigured("VOC_DASHBOARD_PASSWORD must be at least 12 characters")

    @server.before_request
    def _check():
        if request.path in OPEN_PATHS:
            return None
        auth = request.authorization
        ok = (auth is not None and auth.type == "basic"
              and hmac.compare_digest((auth.username or "").encode(), user.encode())
              and hmac.compare_digest((auth.password or "").encode(), password.encode()))
        if not ok:
            return Response("Login required", 401, {"WWW-Authenticate": 'Basic realm="Voice of Customer"'})
        return None

    return True
