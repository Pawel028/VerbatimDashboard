"""Evaluate model labels against a labelled gold set (KPIs: 'Model quality').

Gold CSV columns: platform, comment_id, sentiment, intent (either label may be blank).
Targets from the NLP Pipeline sheet: sentiment macro-F1 >= 0.75, intent >= 0.70 (MVP).
"""
from __future__ import annotations

import pandas as pd
from sklearn.metrics import classification_report, f1_score
from sqlalchemy import Engine, select

from voc.storage.schema import enrichment, label_feedback

TARGETS = {"sentiment": 0.75, "intent": 0.70}


def evaluate(engine: Engine, tenant_id: str, gold_csv: str) -> dict:
    gold = pd.read_csv(gold_csv, dtype=str).fillna("")
    with engine.connect() as c:
        pred = pd.read_sql(select(enrichment.c.platform, enrichment.c.comment_id, enrichment.c.sentiment,
                                  enrichment.c.intent, enrichment.c.language)
                           .where(enrichment.c.tenant_id == tenant_id), c)
    m = gold.merge(pred, on=["platform", "comment_id"], suffixes=("_gold", "_pred"))
    out: dict = {"n_gold": int(len(gold)), "n_matched": int(len(m))}
    for field in ("sentiment", "intent"):
        sub = m[m[f"{field}_gold"] != ""]
        if sub.empty:
            continue
        f1 = f1_score(sub[f"{field}_gold"], sub[f"{field}_pred"], average="macro", zero_division=0)
        out[field] = {"macro_f1": round(float(f1), 3), "target": TARGETS[field], "meets_target": f1 >= TARGETS[field],
                      "n": int(len(sub)),
                      "by_language": {lang: round(float(f1_score(g[f"{field}_gold"], g[f"{field}_pred"],
                                                                 average="macro", zero_division=0)), 3)
                                      for lang, g in sub.groupby("language") if len(g) >= 5},
                      "report": classification_report(sub[f"{field}_gold"], sub[f"{field}_pred"],
                                                      zero_division=0, output_dict=True)}
    return out


def export_feedback(engine: Engine, tenant_id: str) -> pd.DataFrame:
    """Analyst corrections, ready to append to the gold set / training data."""
    with engine.connect() as c:
        return pd.read_sql(select(label_feedback).where(label_feedback.c.tenant_id == tenant_id), c)
