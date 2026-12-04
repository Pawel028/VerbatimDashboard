"""Command line entry point:  voc <command> --help"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

from voc.settings import ROOT


def _engine():
    from voc.storage.db import init_db
    return init_db()


def cmd_init_db(a):
    _engine()
    print("database ready")


def cmd_seed_demo(a):
    from voc import sample_data
    from voc.storage import repository as repo
    from voc.storage.normalize import normalize_row

    eng = _engine()
    repo.ensure_tenant(eng, a.tenant, "Demo Restaurant (SYNTHETIC)", "restaurant", is_synthetic=True)
    rows = sample_data.generate(n=a.n)
    print(repo.upsert_verbatims(eng, [normalize_row(r, a.tenant, "synthetic", True) for r in rows]))
    gold = ROOT / "data" / "gold" / f"{a.tenant}_synthetic_gold.csv"
    gold.parent.mkdir(parents=True, exist_ok=True)
    with open(gold, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["platform", "comment_id", "sentiment", "intent"])
        for r in rows:
            if r["_gold"]:
                w.writerow([r["platform"], r["comment_id"], r["_gold"]["sentiment"], r["_gold"]["intent"]])
    print(f"synthetic gold labels: {gold}")


def cmd_ingest_csv(a):
    from voc.collection.csv_upload import read_many
    from voc.security.privacy import hash_author
    from voc.storage import repository as repo
    from voc.storage.normalize import normalize_row

    eng = _engine()
    repo.ensure_tenant(eng, a.tenant, a.name or a.tenant, a.industry)
    rows = []
    for fname, rec in read_many(a.pattern):
        rec["author_hash"] = hash_author(rec.pop("author_id", None))
        rows.append(normalize_row(rec, a.tenant, source_file=fname))
    print(f"read {len(rows)} rows from files matching {a.pattern}")
    print(repo.upsert_verbatims(eng, rows))


def cmd_collect(a):
    from voc.collection.sync import sync_tenant
    from voc.storage import repository as repo

    eng = _engine()
    repo.ensure_tenant(eng, a.tenant, a.name or a.tenant, a.industry)
    print(json.dumps(sync_tenant(eng, a.tenant, a.platforms, full=a.full), indent=2, default=str))


def cmd_enrich(a):
    from voc.nlp.pipeline import enrich_tenant
    print(json.dumps(enrich_tenant(_engine(), a.tenant, use_llm=not a.no_llm), indent=2, default=str))


def cmd_set_dimensions(a):
    import yaml

    from voc.dimensions.taxonomy import Taxonomy
    from voc.nlp.pipeline import enrich_tenant
    from voc.storage import repository as repo

    eng = _engine()
    with open(a.file, encoding="utf-8") as f:
        t = Taxonomy.from_dict(yaml.safe_load(f))
    for w in t.warnings:
        print("warning:", w)
    version = repo.save_dimension_config(eng, a.tenant, t.to_dict())
    print(f"saved taxonomy version {version}; re-scoring history (backfill)")
    print(json.dumps(enrich_tenant(eng, a.tenant, use_llm=not a.no_llm), indent=2, default=str))


def cmd_evaluate(a):
    from voc.mlops.evaluate import evaluate
    res = evaluate(_engine(), a.tenant, a.gold)
    for k in ("sentiment", "intent"):
        if k in res:
            res[k].pop("report", None)
    print(json.dumps(res, indent=2))


def cmd_alerts(a):
    from voc.analytics.data import Filters, apply_filters, load_frames
    from voc.analytics.metrics import negative_spikes
    from voc.nlp.pipeline import tenant_taxonomy
    from voc.notifications.alerts import ConsoleSink

    eng = _engine()
    v, _, _ = load_frames(eng, a.tenant)
    alerts = negative_spikes(apply_filters(v, Filters()), tenant_taxonomy(eng, a.tenant))
    ConsoleSink().send(a.tenant, alerts) if alerts else print("no alerts")


def cmd_prelabel(a):
    from voc.genai import agents, llm
    from voc.storage import repository as repo
    if not llm.enabled():
        sys.exit("set ANTHROPIC_API_KEY to use the labelling assistant")
    df = repo.load_verbatims(_engine(), a.tenant).head(a.limit)
    labels = agents.prelabel(a.tenant, list(zip(df["comment_id"], df["text"])))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["platform", "comment_id", "text", "sentiment", "intent", "confirmed_by_analyst"])
        for r in df.itertuples():
            lab = labels.get(r.comment_id, {})
            w.writerow([r.platform, r.comment_id, r.text, lab.get("sentiment", ""), lab.get("intent", ""), ""])
    print(f"draft labels written to {a.out}; an analyst must confirm them before use")


def cmd_bootstrap(a):
    """Start-up step for hosts without a shell (Render free plan): create tables and, when
    VOC_SEED_DEMO=1, load and enrich the SYNTHETIC demo tenant once (skipped if it has data)."""
    import os

    from sqlalchemy import func, select

    from voc.storage.schema import enrichment, verbatim

    eng = _engine()
    if os.getenv("VOC_SEED_DEMO", "").lower() not in ("1", "true", "yes"):
        print("database ready (VOC_SEED_DEMO not set, no demo data loaded)")
        return
    with eng.connect() as c:
        n = c.execute(select(func.count()).select_from(verbatim).where(verbatim.c.tenant_id == a.tenant)).scalar()
        e = c.execute(select(func.count()).select_from(enrichment).where(enrichment.c.tenant_id == a.tenant)).scalar()
    if not n:
        cmd_seed_demo(argparse.Namespace(tenant=a.tenant, n=480))
    if not e:
        cmd_enrich(argparse.Namespace(tenant=a.tenant, no_llm=True))
    print(f"demo tenant '{a.tenant}' ready")


def cmd_api(a):
    import uvicorn
    uvicorn.run("voc.api.app:app", host=a.host, port=a.port, reload=False)


def cmd_dashboard(a):
    from voc.dashboard.app import create_app
    create_app().run(host=a.host, port=a.port, debug=a.debug)


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="voc", description="Voice of Customer platform")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init-db", help="create tables").set_defaults(fn=cmd_init_db)

    s = sub.add_parser("bootstrap", help="create tables; with VOC_SEED_DEMO=1 load the demo tenant once")
    s.add_argument("--tenant", default="demo")
    s.set_defaults(fn=cmd_bootstrap)

    s = sub.add_parser("seed-demo", help="load the SYNTHETIC restaurant demo tenant")
    s.add_argument("--tenant", default="demo")
    s.add_argument("-n", type=int, default=480)
    s.set_defaults(fn=cmd_seed_demo)

    s = sub.add_parser("ingest-csv", help="load comments_*.csv files from the starter script / uploads")
    s.add_argument("pattern", help="glob, e.g. '../comments_*.csv'")
    s.add_argument("--tenant", required=True)
    s.add_argument("--name")
    s.add_argument("--industry", default="general")
    s.set_defaults(fn=cmd_ingest_csv)

    s = sub.add_parser("collect", help="incremental sync from the official APIs")
    s.add_argument("--tenant", required=True)
    s.add_argument("--name")
    s.add_argument("--industry", default="general")
    s.add_argument("--platforms", nargs="*", default=["instagram", "facebook", "google"])
    s.add_argument("--full", action="store_true", help="ignore checkpoints")
    s.set_defaults(fn=cmd_collect)

    s = sub.add_parser("enrich", help="run the NLP + GenAI pipeline for a tenant")
    s.add_argument("--tenant", required=True)
    s.add_argument("--no-llm", action="store_true")
    s.set_defaults(fn=cmd_enrich)

    s = sub.add_parser("set-dimensions", help="save a new taxonomy version and backfill")
    s.add_argument("file")
    s.add_argument("--tenant", required=True)
    s.add_argument("--no-llm", action="store_true")
    s.set_defaults(fn=cmd_set_dimensions)

    s = sub.add_parser("evaluate", help="macro-F1 against a gold CSV")
    s.add_argument("--tenant", required=True)
    s.add_argument("--gold", required=True)
    s.set_defaults(fn=cmd_evaluate)

    s = sub.add_parser("alerts", help="print negative-spike alerts")
    s.add_argument("--tenant", required=True)
    s.set_defaults(fn=cmd_alerts)

    s = sub.add_parser("prelabel", help="LLM draft labels for annotators")
    s.add_argument("--tenant", required=True)
    s.add_argument("--out", default=str(Path("data") / "prelabels.csv"))
    s.add_argument("--limit", type=int, default=200)
    s.set_defaults(fn=cmd_prelabel)

    for name, fn, port in (("api", cmd_api, 8000), ("dashboard", cmd_dashboard, 8050)):
        s = sub.add_parser(name)
        s.add_argument("--host", default="127.0.0.1")
        s.add_argument("--port", type=int, default=port)
        if name == "dashboard":
            s.add_argument("--debug", action="store_true")
        s.set_defaults(fn=fn)

    a = p.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
