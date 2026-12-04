"""Password protection for the Dash dashboard (HTTP Basic auth on the Flask server).

Set VOC_DASHBOARD_USER and VOC_DASHBOARD_PASSWORD. When the dashboard runs on a public host
(Render sets RENDER=true, or set VOC_DASHBOARD_REQUIRE_LOGIN=1), it refuses to start without a
password, so it can never be exposed by accident. /healthz stays open for the platform's probe.
One shared login for now; per-user accounts (OIDC) are a later step.
"""
from __future__ import annotations

import hmac
import os

from flask import Flask, Response, request

OPEN_PATHS = {"/healthz"}


class LoginNotConfigured(RuntimeError):
    pass


def login_required() -> bool:
    return os.getenv("RENDER", "").lower() == "true" or os.getenv("VOC_DASHBOARD_REQUIRE_LOGIN") == "1"


def protect(server: Flask) -> bool:
    """Install Basic auth on the Flask server. Returns True if a login is active."""
    user = os.getenv("VOC_DASHBOARD_USER", "admin")
    password = os.getenv("VOC_DASHBOARD_PASSWORD", "")

    @server.route("/healthz")
    def healthz():
        return {"status": "ok"}

    if not password:
        if login_required():
            raise LoginNotConfigured("VOC_DASHBOARD_PASSWORD must be set when the dashboard is public")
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
