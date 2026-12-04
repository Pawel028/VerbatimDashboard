import pytest
from flask import Flask

from voc.security import dashboard_login as dl
from voc.settings import normalize_database_url


def test_render_database_url_gets_psycopg_driver():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql+psycopg://u@h/db") == "postgresql+psycopg://u@h/db"
    assert normalize_database_url("sqlite:///data/voc.db") == "sqlite:///data/voc.db"


def _client(monkeypatch, **env):
    for k in ("RENDER", "VOC_DASHBOARD_REQUIRE_LOGIN", "VOC_DASHBOARD_USER", "VOC_DASHBOARD_PASSWORD",
              "VOC_DASHBOARD_PUBLIC", "VOC_DASHBOARD_TENANTS", "VOC_DASHBOARD_LLM"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    app = Flask("t")
    app.route("/")(lambda: "dashboard")
    active = dl.protect(app)
    return active, app.test_client()


def test_public_host_refuses_to_start_without_password(monkeypatch):
    with pytest.raises(dl.LoginNotConfigured):
        _client(monkeypatch, RENDER="true")


def test_local_run_without_password_is_open(monkeypatch):
    active, c = _client(monkeypatch)
    assert not active and c.get("/").status_code == 200


def test_basic_auth(monkeypatch):
    active, c = _client(monkeypatch, RENDER="true", VOC_DASHBOARD_PASSWORD="correct-horse-battery")
    assert active
    assert c.get("/").status_code == 401
    assert c.get("/", auth=("admin", "wrong-password-xx")).status_code == 401
    assert c.get("/", auth=("admin", "correct-horse-battery")).status_code == 200
    assert c.get("/healthz").status_code == 200


def test_public_mode_has_no_login_but_shows_only_listed_tenants(monkeypatch):
    active, c = _client(monkeypatch, RENDER="true", VOC_DASHBOARD_PUBLIC="1")
    assert not active and c.get("/").status_code == 200
    assert dl.tenant_visible("demo") and not dl.tenant_visible("sample")
    assert not dl.llm_allowed()
    monkeypatch.setenv("VOC_DASHBOARD_TENANTS", "demo,acme")
    assert dl.tenant_visible("acme") and not dl.tenant_visible("sample")


def test_private_mode_shows_all_tenants_and_allows_llm(monkeypatch):
    _client(monkeypatch)
    assert dl.tenant_visible("sample") and dl.llm_allowed()
