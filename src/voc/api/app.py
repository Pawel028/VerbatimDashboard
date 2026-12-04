"""REST API over the analytics layer. Run:  voc api   (docs at /docs)

Every request is authenticated with an X-API-Key that maps to one tenant and role
(viewer < analyst < admin), so a caller can only ever read its own tenant (F047).
"""
from __future__ import annotations

import math
from datetime import date
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from voc import __version__
from voc.analytics import metrics as M
from voc.analytics.data import Filters, apply_filters, load_frames
from voc.analytics.export import to_csv
from voc.dimensions.taxonomy import Taxonomy
from voc.genai import agents
from voc.nlp.pipeline import enrich_tenant, tenant_taxonomy
from voc.security.auth import Principal, authenticate
from voc.storage import repository as repo
from voc.storage.db import init_db

app = FastAPI(title="Voice of Customer API", version=__version__)
_engine = None


def engine():
    global _engine
    if _engine is None:
        _engine = init_db()
    return _engine


def principal(x_api_key: Annotated[str | None, Header()] = None) -> Principal:
    p = authenticate(x_api_key)
    if p is None:
        raise HTTPException(401, "invalid or missing X-API-Key")
    return p


def require(role: str):
    def dep(p: Principal = Depends(principal)) -> Principal:
        if not p.can(role):
            raise HTTPException(403, f"requires role {role}")
        return p
    return dep


def filters(start: date | None = None, end: date | None = None,
            platform: Annotated[list[str], Query()] = [],  # noqa: B006
            language: Annotated[list[str], Query()] = [],  # noqa: B006
            dimension: Annotated[list[str], Query()] = [],  # noqa: B006
            sentiment: Annotated[list[str], Query()] = [],  # noqa: B006
            intent: Annotated[list[str], Query()] = [],  # noqa: B006
            topic_id: Annotated[list[int], Query()] = [],  # noqa: B006
            q: str = "") -> Filters:
    return Filters(start, end, platform, language, dimension, sentiment, intent, topic_id, q)


def _clean(obj):
    """NaN -> None so responses are valid JSON."""
    if isinstance(obj, float) and math.isnan(obj):
        return None
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    return obj


def _records(df):
    return _clean(df.astype(object).where(df.notna(), None).to_dict(orient="records"))


def _frames(p: Principal, f: Filters):
    v, d, t = load_frames(engine(), p.tenant_id)
    cur = apply_filters(v, f)
    prev = None
    ps, pe = M.previous_period(v, f.start, f.end)
    if ps:
        prev = apply_filters(v, Filters(ps, pe, f.platforms, f.languages, f.dimensions))
    return v, cur, prev, t


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/v1/me")
def me(p: Principal = Depends(principal)):
    return {"tenant_id": p.tenant_id, "role": p.role}


@app.get("/v1/kpis")
def kpis(p: Principal = Depends(principal), f: Filters = Depends(filters)):
    _, cur, prev, _ = _frames(p, f)
    return _clean(M.kpis(cur, prev, tenant_taxonomy(engine(), p.tenant_id)))


@app.get("/v1/trend")
def trend(p: Principal = Depends(principal), f: Filters = Depends(filters), freq: Literal["D", "W", "M"] = "W"):
    _, cur, _, _ = _frames(p, f)
    g = M.sentiment_trend(cur, freq)
    g["period"] = g["period"].astype(str)
    return _records(g)


@app.get("/v1/platforms")
def platforms(p: Principal = Depends(principal), f: Filters = Depends(filters)):
    _, cur, _, _ = _frames(p, f)
    return _records(M.platform_split(cur))


@app.get("/v1/dimensions/scorecard")
def scorecard(p: Principal = Depends(principal), f: Filters = Depends(filters)):
    _, cur, prev, _ = _frames(p, f)
    return _records(M.dimension_scorecard(cur, tenant_taxonomy(engine(), p.tenant_id), prev))


@app.get("/v1/topics")
def topics(p: Principal = Depends(principal), f: Filters = Depends(filters)):
    _, cur, prev, t = _frames(p, f)
    return _records(M.topic_table(cur, t, prev))


@app.get("/v1/pain-points")
def pain_points(p: Principal = Depends(principal), f: Filters = Depends(filters), n: int = 10):
    _, cur, prev, t = _frames(p, f)
    return _records(M.pain_points(cur, t, prev, n))


@app.get("/v1/alerts")
def alerts(p: Principal = Depends(principal)):
    v, _, _, _ = _frames(p, Filters())
    return M.negative_spikes(apply_filters(v, Filters()), tenant_taxonomy(engine(), p.tenant_id))


VERBATIM_COLS = ["platform", "comment_id", "parent_id", "created_at", "text", "rating", "reply_text", "language",
                 "sentiment", "sentiment_score", "intent", "emotion", "topic_id", "topic_label", "dimensions",
                 "is_spam", "is_synthetic", "labeled_by"]


@app.get("/v1/verbatims")
def verbatims(p: Principal = Depends(principal), f: Filters = Depends(filters),
              limit: int = Query(50, le=500), offset: int = 0):
    _, cur, _, _ = _frames(p, f)
    cur = cur.sort_values("created_at", ascending=False)
    page = cur.iloc[offset:offset + limit][VERBATIM_COLS].copy()
    page["created_at"] = page["created_at"].astype(str)
    return {"total": int(len(cur)), "items": _records(page)}


@app.get("/v1/verbatims/export.csv", response_class=PlainTextResponse)
def export(p: Principal = Depends(require("analyst")), f: Filters = Depends(filters), mask_pii: bool = True):
    _, cur, _, _ = _frames(p, f)
    repo.audit(engine(), p.tenant_id, p.role, "export_csv", f"rows={len(cur)} mask={mask_pii}")
    return PlainTextResponse(to_csv(cur, mask=mask_pii), media_type="text/csv")


@app.get("/v1/insights/{kind}")
def insights(kind: Literal["pain_points", "likes"], p: Principal = Depends(principal),
             f: Filters = Depends(filters)):
    """LLM summary with cited comment ids; numbers come from the metric engine."""
    _, cur, prev, t = _frames(p, f)
    want = "negative" if kind == "pain_points" else "positive"
    sub = cur[cur["sentiment"] == want]
    tt = M.topic_table(cur, t, prev)
    col = "negative" if want == "negative" else "positive"
    top = tt.sort_values(col, ascending=False).head(8) if not tt.empty else tt
    facts = "\n".join(f"- topic '{r.topic_label}': {getattr(r, col)} {want} comments, share of voice {r.share_of_voice}%"
                      for r in top.itertuples()) or "no data"
    items = list(zip(sub["comment_id"], sub["text"]))[:60]
    points = agents.summarise(p.tenant_id, kind.replace("_", " "), facts, items)
    return {"kind": kind, "facts": facts, "points": points, "llm": bool(points)}


class Feedback(BaseModel):
    platform: str
    comment_id: str
    field: Literal["sentiment", "intent"]
    value: str = Field(min_length=1, max_length=32)


@app.post("/v1/feedback")
def feedback(body: Feedback, p: Principal = Depends(require("analyst"))):
    allowed = {"sentiment": {"positive", "neutral", "negative"},
               "intent": {"pain_point", "dislike", "like", "praise", "suggestion", "question", "other"}}
    if body.value not in allowed[body.field]:
        raise HTTPException(422, f"value must be one of {sorted(allowed[body.field])}")
    repo.add_feedback(engine(), p.tenant_id, body.platform, body.comment_id, body.field, body.value, p.role)
    return {"ok": True}


@app.get("/v1/dimensions")
def get_dimensions(p: Principal = Depends(principal)):
    t = tenant_taxonomy(engine(), p.tenant_id)
    return {"version": t.version, **t.to_dict()}


@app.put("/v1/dimensions")
def put_dimensions(body: dict, p: Principal = Depends(require("admin"))):
    try:
        t = Taxonomy.from_dict(body)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, f"invalid taxonomy: {e}") from e
    version = repo.save_dimension_config(engine(), p.tenant_id, t.to_dict())
    repo.audit(engine(), p.tenant_id, p.role, "update_dimensions", f"version={version}")
    result = enrich_tenant(engine(), p.tenant_id)   # backfill (F044); move to a job queue at scale
    return {"version": version, "warnings": t.warnings, "backfill": result}
