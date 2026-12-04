"""Tenant-scoped data access for analytics: one flat frame per verbatim plus a dimension frame."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd
from sqlalchemy import Engine, and_, select

from voc.storage.schema import dimension_label, enrichment, topic, verbatim


@dataclass
class Filters:
    start: date | None = None
    end: date | None = None
    platforms: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    dimensions: list[str] = field(default_factory=list)
    sentiments: list[str] = field(default_factory=list)
    intents: list[str] = field(default_factory=list)
    topic_ids: list[int] = field(default_factory=list)
    search: str = ""
    include_spam: bool = False


def load_frames(engine: Engine, tenant_id: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(verbatims joined with enrichment, dimension labels, topics) for one tenant."""
    j = verbatim.outerjoin(enrichment, and_(verbatim.c.tenant_id == enrichment.c.tenant_id,
                                            verbatim.c.platform == enrichment.c.platform,
                                            verbatim.c.comment_id == enrichment.c.comment_id))
    cols = [verbatim.c.platform, verbatim.c.comment_id, verbatim.c.post_id, verbatim.c.parent_id,
            verbatim.c.created_at, verbatim.c.text, verbatim.c.rating, verbatim.c.reply_text,
            verbatim.c.location_id, verbatim.c.is_synthetic, enrichment.c.clean_text, enrichment.c.language,
            enrichment.c.sentiment, enrichment.c.sentiment_score, enrichment.c.sentiment_confidence,
            enrichment.c.emotion, enrichment.c.intent, enrichment.c.topic_id, enrichment.c.is_spam,
            enrichment.c.labeled_by]
    with engine.connect() as c:
        v = pd.read_sql(select(*cols).select_from(j).where(verbatim.c.tenant_id == tenant_id), c)
        d = pd.read_sql(select(dimension_label).where(dimension_label.c.tenant_id == tenant_id), c)
        t = pd.read_sql(select(topic).where(topic.c.tenant_id == tenant_id), c)
    v["created_at"] = pd.to_datetime(v["created_at"], utc=True)
    v["date"] = v["created_at"].dt.date
    v["is_spam"] = v["is_spam"].fillna(False).astype(bool)
    v["sentiment"] = v["sentiment"].fillna("neutral")
    labels = dict(zip(t["topic_id"], t["label"])) if not t.empty else {}
    v["topic_label"] = v["topic_id"].map(labels).fillna("Unassigned")
    dims = d.groupby(["platform", "comment_id"])["dimension"].apply(lambda s: sorted(set(s)))
    v = v.merge(dims.rename("dimensions").reset_index(), on=["platform", "comment_id"], how="left")
    v["dimensions"] = v["dimensions"].apply(lambda x: x if isinstance(x, list) else [])
    return v, d, t


def apply_filters(v: pd.DataFrame, f: Filters) -> pd.DataFrame:
    m = pd.Series(True, index=v.index)
    if not f.include_spam:
        m &= ~v["is_spam"]
    if f.start:
        m &= v["date"] >= f.start
    if f.end:
        m &= v["date"] <= f.end
    if f.platforms:
        m &= v["platform"].isin(f.platforms)
    if f.languages:
        m &= v["language"].isin(f.languages)
    if f.sentiments:
        m &= v["sentiment"].isin(f.sentiments)
    if f.intents:
        m &= v["intent"].isin(f.intents)
    if f.topic_ids:
        m &= v["topic_id"].isin(f.topic_ids)
    if f.dimensions:
        want = set(f.dimensions)
        unclassified = "Unclassified" in want
        m &= v["dimensions"].apply(lambda ds: bool(want & set(ds)) or (unclassified and not ds))
    if f.search:
        m &= v["text"].str.contains(f.search, case=False, regex=False, na=False)
    return v[m]
