from fastapi.testclient import TestClient

from voc import sample_data
from voc.analytics.data import Filters, apply_filters, load_frames
from voc.analytics.metrics import nss
from voc.nlp.pipeline import enrich_tenant
from voc.storage import repository as repo
from voc.storage.normalize import normalize_row


def _seed(engine):
    repo.ensure_tenant(engine, "demo", "Demo (SYNTHETIC)", "restaurant", is_synthetic=True)
    rows = sample_data.generate(n=200, seed=1)
    repo.upsert_verbatims(engine, [normalize_row(r, "demo", "synthetic", True) for r in rows])
    return enrich_tenant(engine, "demo", use_llm=False)


def test_pipeline_end_to_end(engine):
    res = _seed(engine)
    assert res["enriched"] > 200 and res["topics"] >= 3 and res["dimension_labels"] > 0
    v, d, t = load_frames(engine, "demo")
    assert v["sentiment"].notna().all()
    assert v["is_synthetic"].all()
    assert set(d["dimension"]) <= {"Food Quality", "Service", "Price & Value", "Ambience & Hygiene", "Delivery / Online"}
    # spam is flagged and excluded by default filters
    assert v["is_spam"].any() and not apply_filters(v, Filters())["is_spam"].any()
    # idempotent re-run
    assert enrich_tenant(engine, "demo", use_llm=False)["enriched"] == res["enriched"]


def test_nss_formula():
    import pandas as pd
    assert nss(pd.Series(["positive"] * 6 + ["neutral"] * 2 + ["negative"] * 2)) == 40.0


def test_api_auth_and_scoping(engine, monkeypatch):
    _seed(engine)
    repo.ensure_tenant(engine, "other", "Other")
    monkeypatch.setenv("VOC_API_KEYS", "k-view:demo:viewer,k-an:demo:analyst,k-other:other:admin")
    import voc.api.app as api
    api._engine = engine
    c = TestClient(api.app)
    assert c.get("/v1/kpis").status_code == 401
    k = c.get("/v1/kpis", headers={"X-API-Key": "k-view"}).json()
    assert k["volume"] > 0
    assert c.get("/v1/kpis", headers={"X-API-Key": "k-other"}).json()["volume"] == 0   # no cross-tenant reads
    assert c.get("/v1/verbatims/export.csv", headers={"X-API-Key": "k-view"}).status_code == 403
    exp = c.get("/v1/verbatims/export.csv", headers={"X-API-Key": "k-an"})
    assert exp.status_code == 200 and exp.text.startswith("created_at")
    items = c.get("/v1/verbatims?limit=1", headers={"X-API-Key": "k-view"}).json()["items"]
    body = {"platform": items[0]["platform"], "comment_id": items[0]["comment_id"], "field": "sentiment",
            "value": "negative"}
    assert c.post("/v1/feedback", json=body, headers={"X-API-Key": "k-view"}).status_code == 403
    assert c.post("/v1/feedback", json=body, headers={"X-API-Key": "k-an"}).status_code == 200
    # analyst correction survives re-enrichment
    enrich_tenant(engine, "demo", use_llm=False)
    v, _, _ = load_frames(engine, "demo")
    row = v[v["comment_id"] == body["comment_id"]].iloc[0]
    assert row["sentiment"] == "negative" and row["labeled_by"] == "analyst"
    for path in ("/v1/trend", "/v1/topics", "/v1/pain-points", "/v1/dimensions/scorecard", "/v1/alerts",
                 "/v1/insights/pain_points", "/v1/dimensions"):
        assert c.get(path, headers={"X-API-Key": "k-view"}).status_code == 200, path
