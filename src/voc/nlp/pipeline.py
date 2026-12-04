"""End-to-end enrichment for one tenant (Architecture Flow steps 4-8).

Re-runs are idempotent: labels are recomputed from the verbatims and taxonomy, topics are
refit per tenant, and analyst corrections (label_feedback) are re-applied on top.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import Engine, select

from voc.dimensions.taxonomy import Taxonomy, load_taxonomy
from voc.genai import agents, llm
from voc.nlp.clean import clean_text, text_only, tokens
from voc.nlp.dimension_map import DimensionMapper
from voc.nlp.emoji_lex import is_emoji_only
from voc.nlp.intent import classify_intent
from voc.nlp.language import detect_language
from voc.nlp.sentiment import get_sentiment_fn
from voc.nlp.spam import is_spam
from voc.nlp.topics import REACTION_TOPIC, fit_topics
from voc.storage import repository as repo
from voc.storage.schema import label_feedback, tenant

log = logging.getLogger(__name__)
LLM_SENTIMENT_CONFIDENCE = 0.5
LLM_MAX_PER_RUN = 300


def tenant_taxonomy(engine: Engine, tenant_id: str) -> Taxonomy:
    latest = repo.latest_dimension_config(engine, tenant_id)
    if latest:
        t = Taxonomy.from_dict(latest[1])
        t.version = latest[0]
        return t
    with engine.connect() as c:
        industry = c.execute(select(tenant.c.industry).where(tenant.c.tenant_id == tenant_id)).scalar()
    t = load_taxonomy(industry or "general")
    t.version = repo.save_dimension_config(engine, tenant_id, t.to_dict())
    return t


def _analyst_overrides(engine: Engine, tenant_id: str) -> dict[tuple[str, str, str], str]:
    q = (select(label_feedback.c.platform, label_feedback.c.comment_id, label_feedback.c.field,
                label_feedback.c.new_value)
         .where(label_feedback.c.tenant_id == tenant_id).order_by(label_feedback.c.created_at))
    with engine.connect() as c:
        return {(r.platform, r.comment_id, r.field): r.new_value for r in c.execute(q)}


def enrich_tenant(engine: Engine, tenant_id: str, use_llm: bool = True) -> dict:
    df = repo.load_verbatims(engine, tenant_id)
    if df.empty:
        return {"enriched": 0}
    taxonomy = tenant_taxonomy(engine, tenant_id)
    mapper = DimensionMapper(taxonomy)
    sentiment_fn = get_sentiment_fn()
    use_llm = use_llm and llm.enabled()
    now = datetime.now(timezone.utc)

    rows, dim_rows = [], []
    for r in df.itertuples(index=False):
        text = r.text or ""
        lang, script = detect_language(text)
        spam = is_spam(text)
        s = sentiment_fn(text)
        # Google star rating is strong evidence when text is thin.
        if r.rating is not None and not pd.isna(r.rating) and s.confidence < 0.6:
            star = {1: -0.8, 2: -0.5, 3: 0.0, 4: 0.5, 5: 0.8}[int(r.rating)]
            score = round((s.score + 2 * star) / 3, 3)
            s.score, s.confidence = score, max(s.confidence, 0.6)
            s.label = "positive" if score > 0.15 else "negative" if score < -0.15 else "neutral"
        rows.append({
            "tenant_id": tenant_id, "platform": r.platform, "comment_id": r.comment_id,
            "clean_text": clean_text(text), "language": lang, "script": script,
            "sentiment": s.label, "sentiment_score": s.score, "sentiment_confidence": s.confidence,
            "emotion": s.emotion, "intent": classify_intent(text, s.label, s.score), "is_spam": spam,
            "topic_id": None, "keywords": None, "model_version": f"{s.model}|tax-v{taxonomy.version}",
            "labeled_by": "model", "enriched_at": now,
        })
        if not spam:
            for h in mapper.map(text):
                dim_rows.append({"tenant_id": tenant_id, "platform": r.platform, "comment_id": r.comment_id,
                                 "dimension": h.dimension, "sub_dimension": h.sub_dimension,
                                 "polarity": s.label, "confidence": h.confidence, "method": h.method})

    by_id = {row["comment_id"]: row for row in rows}
    llm_stats = {"sentiment_rescored": 0, "dimension_zero_shot": 0}
    if use_llm:
        # Sentiment/intent fallback for low-confidence comments (NLP Pipeline row 5).
        low = [(row["comment_id"], df.loc[i, "text"]) for i, row in enumerate(rows)
               if row["sentiment_confidence"] < LLM_SENTIMENT_CONFIDENCE and not row["is_spam"]
               and row["language"] != "emoji"][:LLM_MAX_PER_RUN]
        for cid, lab in agents.prelabel(tenant_id, low).items():
            if cid in by_id:
                by_id[cid].update(sentiment=lab["sentiment"], intent=lab["intent"], sentiment_confidence=0.8)
                by_id[cid]["model_version"] += "|llm"
                llm_stats["sentiment_rescored"] += 1
        # Zero-shot dimensions for comments the rules could not place.
        mapped = {d["comment_id"] for d in dim_rows}
        todo = [(row["comment_id"], df.loc[i, "text"]) for i, row in enumerate(rows)
                if row["comment_id"] not in mapped and not row["is_spam"] and len(tokens(df.loc[i, "text"])) >= 3
                ][:LLM_MAX_PER_RUN]
        keymap = {d.key: d for d in taxonomy.dimensions}
        for cid, keys in agents.classify_dimensions(tenant_id, taxonomy, todo).items():
            row = by_id[cid]
            for k in keys:
                d = keymap[k]
                dim_rows.append({"tenant_id": tenant_id, "platform": row["platform"], "comment_id": cid,
                                 "dimension": d.name, "sub_dimension": d.sub_dimension,
                                 "polarity": row["sentiment"], "confidence": 0.7, "method": "llm"})
                llm_stats["dimension_zero_shot"] += 1

    # Analyst corrections win.
    for (platform, cid, field), value in _analyst_overrides(engine, tenant_id).items():
        row = by_id.get(cid)
        if row and row["platform"] == platform and field in ("sentiment", "intent"):
            row[field], row["labeled_by"] = value, "analyst"
    sent_of = {(r["platform"], r["comment_id"]): r["sentiment"] for r in rows}
    for d in dim_rows:
        d["polarity"] = sent_of[(d["platform"], d["comment_id"])]

    # Topic modelling over non-spam comments (spam gets no topic).
    keep = [i for i, row in enumerate(rows) if not row["is_spam"]]
    docs = [text_only(df.loc[i, "text"]) for i in keep]
    reaction = [is_emoji_only(df.loc[i, "text"]) or not tokens(docs[j]) for j, i in enumerate(keep)]
    # Topics are fit separately for negative and other comments so that pain-point topics are
    # not blurred with praise about the same subject. Ids: negative 0-99, others 100+, emoji -1.
    all_topics: dict[int, dict] = {}
    versions = []
    for offset, in_group in ((0, lambda r: r["sentiment"] == "negative"), (100, lambda r: r["sentiment"] != "negative")):
        grp = [j for j, i in enumerate(keep) if in_group(rows[i])]
        tm = fit_topics([docs[j] for j in grp], [reaction[j] for j in grp])
        versions.append(tm.model_version)
        for j, tid in zip(grp, tm.assignments):
            rows[keep[j]]["topic_id"] = tid if tid == REACTION_TOPIC else tid + offset
        for tid, info in tm.topics.items():
            key = tid if tid == REACTION_TOPIC else tid + offset
            if key in all_topics:
                all_topics[key]["size"] += info["size"]
            else:
                all_topics[key] = {**info, "group": "negative" if offset == 0 else "positive/neutral"}
    for i in keep:
        rows[i]["keywords"] = all_topics.get(rows[i]["topic_id"], {}).get("keywords", [])[:5]
    tm_version = "+".join(versions)

    topic_rows = []
    for tid, info in sorted(all_topics.items()):
        members = [(rows[i]["comment_id"], df.loc[i, "text"]) for i in keep if rows[i]["topic_id"] == tid]
        if tid == REACTION_TOPIC:
            label, desc, by = "Emoji reactions", "Comments made only of emoji", "rule"
        else:
            label, desc, by = (agents.name_topic(tenant_id, info["keywords"], members[:10]) if use_llm
                               else _kw_name(info["keywords"]))
            if by != "llm" and tid < 100 and label != "Other":
                label = f"Complaints: {label}"
        topic_rows.append({"tenant_id": tenant_id, "topic_id": tid, "label": label, "description": desc,
                           "keywords": info["keywords"], "size": info["size"], "labeled_by": by,
                           "model_version": tm_version})

    repo.replace_enrichment(engine, tenant_id, rows, dim_rows, topic_rows)
    return {"enriched": len(rows), "dimension_labels": len(dim_rows), "topics": len(topic_rows),
            "taxonomy_version": taxonomy.version, "llm": llm_stats if use_llm else "off",
            "warnings": taxonomy.warnings}


def _kw_name(keywords: list[str]) -> tuple[str, str, str]:
    from voc.nlp.topics import keyword_label  # noqa: PLC0415
    return keyword_label(keywords), "Keywords: " + ", ".join(keywords[:8]), "keywords"
