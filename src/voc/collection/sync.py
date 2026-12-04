"""Scheduled incremental sync per tenant x source (F006).

Run hourly from cron / Prefect:  voc collect --tenant acme
Re-running creates no duplicates: rows are upserted on (tenant, platform, comment_id)
and each source resumes from its checkpoint (last created_at seen).
"""
from __future__ import annotations

import logging

from sqlalchemy import Engine

from voc.collection.registry import MVP_PLATFORMS, get_connector
from voc.security.privacy import hash_author
from voc.storage import repository as repo
from voc.storage.normalize import normalize_row

log = logging.getLogger(__name__)


def sync_tenant(engine: Engine, tenant_id: str, platforms=MVP_PLATFORMS, full: bool = False) -> dict:
    results = {}
    for platform in platforms:
        conn = get_connector(platform, tenant_id)
        if not conn.configured():
            results[platform] = "skipped (not configured)"
            continue
        since = None if full else repo.get_checkpoint(engine, tenant_id, platform)
        rows, newest = [], since
        try:
            for rec in conn.fetch(since):
                rec["author_hash"] = hash_author(rec.pop("author_id", None))
                row = normalize_row(rec, tenant_id, source_file=f"api:{platform}")
                rows.append(row)
                if row["created_at"] and (newest is None or row["created_at"] > newest):
                    newest = row["created_at"]
            counts = repo.upsert_verbatims(engine, rows)
            repo.set_checkpoint(engine, tenant_id, platform, newest, "ok", len(rows))
            results[platform] = counts
        except Exception as e:  # keep other sources running
            # Save what we got; don't advance the checkpoint past a partial run.
            counts = repo.upsert_verbatims(engine, rows)
            repo.set_checkpoint(engine, tenant_id, platform, None, f"error: {str(e)[:150]}", len(rows))
            results[platform] = f"stopped after {len(rows)} rows ({e})"
            log.warning("%s/%s sync failed: %s", tenant_id, platform, e)
    return results
