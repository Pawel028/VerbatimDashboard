"""Idempotent writes and tenant-scoped reads (F012)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

import pandas as pd
from sqlalchemy import Engine, and_, delete, func, insert, select, update

from voc.storage.schema import (audit_log, dimension_config, dimension_label, enrichment, label_feedback,
                                sync_checkpoint, tenant, topic, verbatim)

KEY = ("tenant_id", "platform", "comment_id")


def ensure_tenant(engine: Engine, tenant_id: str, name: str, industry: str | None = None,
                  is_synthetic: bool = False) -> None:
    with engine.begin() as c:
        if not c.execute(select(tenant.c.tenant_id).where(tenant.c.tenant_id == tenant_id)).first():
            c.execute(insert(tenant).values(tenant_id=tenant_id, name=name, industry=industry,
                                            is_synthetic=is_synthetic, created_at=datetime.now(timezone.utc)))


def list_tenants(engine: Engine) -> list[dict]:
    with engine.connect() as c:
        return [dict(r._mapping) for r in c.execute(select(tenant).order_by(tenant.c.tenant_id))]


def upsert_verbatims(engine: Engine, rows: Iterable[dict]) -> dict:
    """Insert new rows, update changed ones, keyed on (tenant, platform, comment_id).

    Duplicates inside one batch are collapsed (last wins). Returns counts.
    """
    batch: dict[tuple, dict] = {}
    for r in rows:
        if r.get("comment_id"):
            batch[tuple(r[k] for k in KEY)] = r
    inserted = updated = unchanged = 0
    with engine.begin() as c:
        for key, r in batch.items():
            cond = and_(*(verbatim.c[k] == v for k, v in zip(KEY, key)))
            existing = c.execute(select(verbatim.c.text, verbatim.c.rating, verbatim.c.reply_text,
                                        verbatim.c.parent_id).where(cond)).first()
            if existing is None:
                c.execute(insert(verbatim).values(**r))
                inserted += 1
            elif (existing.text, existing.rating, existing.reply_text, existing.parent_id) != (
                    r["text"], r["rating"], r["reply_text"], r["parent_id"]):
                values = {k: v for k, v in r.items() if k not in KEY and k != "ingested_at"}
                c.execute(update(verbatim).where(cond).values(**values))
                # Text changed: drop stale labels so the comment is re-enriched.
                c.execute(delete(enrichment).where(and_(*(enrichment.c[k] == v for k, v in zip(KEY, key)))))
                c.execute(delete(dimension_label).where(
                    and_(*(dimension_label.c[k] == v for k, v in zip(KEY, key)))))
                updated += 1
            else:
                unchanged += 1
    return {"inserted": inserted, "updated": updated, "unchanged": unchanged}


def load_verbatims(engine: Engine, tenant_id: str, only_unenriched: bool = False) -> pd.DataFrame:
    q = select(verbatim).where(verbatim.c.tenant_id == tenant_id)
    if only_unenriched:
        sub = select(enrichment.c.comment_id).where(
            and_(enrichment.c.tenant_id == tenant_id, enrichment.c.platform == verbatim.c.platform,
                 enrichment.c.comment_id == verbatim.c.comment_id))
        q = q.where(~sub.exists())
    with engine.connect() as c:
        return pd.read_sql(q, c)


def thread_tree(df: pd.DataFrame) -> dict[str, list[str]]:
    """parent comment_id -> list of reply comment_ids."""
    tree: dict[str, list[str]] = {}
    for _, r in df[df["parent_id"].notna()].iterrows():
        tree.setdefault(r["parent_id"], []).append(r["comment_id"])
    return tree


def replace_enrichment(engine: Engine, tenant_id: str, rows: list[dict], dim_rows: list[dict],
                       topics: list[dict] | None) -> None:
    with engine.begin() as c:
        keys = {(r["platform"], r["comment_id"]) for r in rows}
        for platform, cid in keys:
            cond_e = and_(enrichment.c.tenant_id == tenant_id, enrichment.c.platform == platform,
                          enrichment.c.comment_id == cid)
            cond_d = and_(dimension_label.c.tenant_id == tenant_id, dimension_label.c.platform == platform,
                          dimension_label.c.comment_id == cid, dimension_label.c.method != "analyst")
            c.execute(delete(enrichment).where(cond_e))
            c.execute(delete(dimension_label).where(cond_d))
        if rows:
            c.execute(insert(enrichment), rows)
        if dim_rows:
            c.execute(insert(dimension_label), dim_rows)
        if topics is not None:
            c.execute(delete(topic).where(topic.c.tenant_id == tenant_id))
            if topics:
                c.execute(insert(topic), topics)


def update_topic_label(engine: Engine, tenant_id: str, topic_id: int, label: str, description: str | None,
                       labeled_by: str) -> None:
    with engine.begin() as c:
        c.execute(update(topic).where(and_(topic.c.tenant_id == tenant_id, topic.c.topic_id == topic_id))
                  .values(label=label, description=description, labeled_by=labeled_by))


def save_dimension_config(engine: Engine, tenant_id: str, config: dict) -> int:
    with engine.begin() as c:
        latest = c.execute(select(func.max(dimension_config.c.version))
                           .where(dimension_config.c.tenant_id == tenant_id)).scalar()
        if latest is not None:
            current = c.execute(select(dimension_config.c.config).where(and_(
                dimension_config.c.tenant_id == tenant_id, dimension_config.c.version == latest))).scalar()
            if current == config:
                return latest
        version = (latest or 0) + 1
        c.execute(insert(dimension_config).values(tenant_id=tenant_id, version=version, config=config,
                                                  created_at=datetime.now(timezone.utc)))
        return version


def latest_dimension_config(engine: Engine, tenant_id: str) -> tuple[int, dict] | None:
    with engine.connect() as c:
        row = c.execute(select(dimension_config.c.version, dimension_config.c.config)
                        .where(dimension_config.c.tenant_id == tenant_id)
                        .order_by(dimension_config.c.version.desc()).limit(1)).first()
        return (row.version, row.config) if row else None


def get_checkpoint(engine: Engine, tenant_id: str, platform: str) -> datetime | None:
    with engine.connect() as c:
        v = c.execute(select(sync_checkpoint.c.last_created_at).where(and_(
            sync_checkpoint.c.tenant_id == tenant_id, sync_checkpoint.c.platform == platform))).scalar()
    if v is not None and v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return v


def set_checkpoint(engine: Engine, tenant_id: str, platform: str, last_created_at: datetime | None,
                   status: str, rows: int) -> None:
    now = datetime.now(timezone.utc)
    with engine.begin() as c:
        cond = and_(sync_checkpoint.c.tenant_id == tenant_id, sync_checkpoint.c.platform == platform)
        if c.execute(select(sync_checkpoint.c.platform).where(cond)).first():
            values = dict(last_run_at=now, last_status=status, rows_last_run=rows)
            if last_created_at:
                values["last_created_at"] = last_created_at
            c.execute(update(sync_checkpoint).where(cond).values(**values))
        else:
            c.execute(insert(sync_checkpoint).values(tenant_id=tenant_id, platform=platform,
                                                     last_created_at=last_created_at, last_run_at=now,
                                                     last_status=status, rows_last_run=rows))


def add_feedback(engine: Engine, tenant_id: str, platform: str, comment_id: str, field: str,
                 new_value: str, role: str) -> None:
    col = {"sentiment": enrichment.c.sentiment, "intent": enrichment.c.intent}.get(field)
    cond = and_(enrichment.c.tenant_id == tenant_id, enrichment.c.platform == platform,
                enrichment.c.comment_id == comment_id)
    with engine.begin() as c:
        old = c.execute(select(col).where(cond)).scalar() if col is not None else None
        c.execute(insert(label_feedback).values(
            tenant_id=tenant_id, platform=platform, comment_id=comment_id, field=field, old_value=old,
            new_value=new_value, user_role=role, created_at=datetime.now(timezone.utc)))
        if col is not None:
            c.execute(update(enrichment).where(cond).values({col.name: new_value, "labeled_by": "analyst"}))


def audit(engine: Engine, tenant_id: str | None, role: str | None, action: str, detail: str = "") -> None:
    with engine.begin() as c:
        c.execute(insert(audit_log).values(tenant_id=tenant_id, role=role, action=action, detail=detail[:2000],
                                           created_at=datetime.now(timezone.utc)))
