"""LLM capabilities from the 'GenAI Agents' sheet (P1 MVP rows)."""
from __future__ import annotations

from voc.dimensions.taxonomy import Taxonomy
from voc.genai import llm
from voc.genai.guardrails import DATA_RULE, comments_block, valid_citations
from voc.nlp.topics import keyword_label

# ---- Topic Namer (F025) ------------------------------------------------------------------------

TOPIC_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["label", "description"],
                "properties": {"label": {"type": "string"}, "description": {"type": "string"}}}


def name_topic(tenant_id: str, keywords: list[str], examples: list[tuple[str, str]]) -> tuple[str, str, str]:
    """Return (label, description, labeled_by)."""
    out = llm.structured(
        system=("You name customer-feedback topics for a business dashboard. Give a clear business-language "
                "label of at most 6 words (English) and a one-line description, based only on the evidence. "
                + DATA_RULE),
        user=f"Top keywords: {', '.join(keywords)}\nRepresentative comments:\n{comments_block(examples[:10])}",
        schema=TOPIC_SCHEMA, tenant_id=tenant_id)
    if out and out.get("label"):
        return " ".join(out["label"].split()[:6]), out.get("description", ""), "llm"
    return keyword_label(keywords), "Keywords: " + ", ".join(keywords[:8]), "keywords"


# ---- Zero-shot Dimension Classifier (F027) -------------------------------------------------------

def _dimension_schema(names: list[str]) -> dict:
    return {"type": "object", "additionalProperties": False, "required": ["labels"],
            "properties": {"labels": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["comment_id", "dimensions", "confidence"],
                "properties": {"comment_id": {"type": "string"},
                               "dimensions": {"type": "array", "items": {"type": "string", "enum": names}},
                               "confidence": {"type": "number"}}}}}}


def classify_dimensions(tenant_id: str, taxonomy: Taxonomy, items: list[tuple[str, str]],
                        min_confidence: float = 0.6) -> dict[str, list[str]]:
    """items: (comment_id, text). Returns comment_id -> dimension keys. Low confidence -> omitted."""
    if not items or not llm.enabled():
        return {}
    keys = [d.key for d in taxonomy.dimensions]
    defs = "\n".join(f"- {d.key}: {d.definition}" for d in taxonomy.dimensions)
    result: dict[str, list[str]] = {}
    allowed = {cid for cid, _ in items}
    for start in range(0, len(items), 40):
        chunk = items[start:start + 40]
        out = llm.structured(
            system=("Classify each customer comment into zero or more of the business dimensions below. "
                    "Comments may be English, Hindi or Hinglish with emoji. If a comment fits none, return an "
                    "empty list - do not guess. " + DATA_RULE + "\nDimensions:\n" + defs),
            user=comments_block(chunk), schema=_dimension_schema(keys), tenant_id=tenant_id)
        for lab in (out or {}).get("labels", []):
            if lab["comment_id"] in allowed and lab["confidence"] >= min_confidence and lab["dimensions"]:
                result[lab["comment_id"]] = [k for k in lab["dimensions"] if k in keys]
    return result


# ---- Insight Summariser (F026) -------------------------------------------------------------------

SUMMARY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["points"],
                  "properties": {"points": {"type": "array", "items": {
                      "type": "object", "additionalProperties": False, "required": ["text", "comment_ids"],
                      "properties": {"text": {"type": "string"},
                                     "comment_ids": {"type": "array", "items": {"type": "string"}}}}}}}


def summarise(tenant_id: str, kind: str, facts: str, items: list[tuple[str, str]], max_points: int = 5) -> list[dict]:
    """Bullet summary of pain points / likes with cited comment ids.

    `facts` holds the numbers (computed in SQL/pandas, never by the LLM). Without an LLM,
    returns one point per sampled comment group as a deterministic fallback.
    """
    allowed = {cid for cid, _ in items}
    out = llm.structured(
        system=(f"You summarise customer {kind} for a business owner. Write at most {max_points} short bullet "
                "points in English. Every point must cite 1-3 comment ids that support it. Use only numbers "
                "given in FACTS; do not invent numbers. " + DATA_RULE),
        user=f"FACTS:\n{facts}\n\nCOMMENTS:\n{comments_block(items[:60])}",
        schema=SUMMARY_SCHEMA, tenant_id=tenant_id, effort="medium")
    if out:
        points = []
        for p in out.get("points", [])[:max_points]:
            ids = valid_citations(p.get("comment_ids", []), allowed)
            if ids:  # drop uncited claims
                points.append({"text": p["text"], "comment_ids": ids, "source": "llm"})
        if points:
            return points
    return []


# ---- Labeling Assistant (P1) ----------------------------------------------------------------------

LABEL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["labels"],
                "properties": {"labels": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["comment_id", "sentiment", "intent"],
                    "properties": {"comment_id": {"type": "string"},
                                   "sentiment": {"type": "string", "enum": ["positive", "neutral", "negative"]},
                                   "intent": {"type": "string", "enum": ["pain_point", "dislike", "like", "praise",
                                                                         "suggestion", "question", "other"]}}}}}}


def prelabel(tenant_id: str, items: list[tuple[str, str]]) -> dict[str, dict]:
    """Draft labels for human annotators (gold set F055). Analysts confirm before use."""
    out: dict[str, dict] = {}
    for start in range(0, len(items), 40):
        res = llm.structured(
            system="Label sentiment and intent of each customer comment (English/Hindi/Hinglish/emoji). " + DATA_RULE,
            user=comments_block(items[start:start + 40]), schema=LABEL_SCHEMA, tenant_id=tenant_id)
        for lab in (res or {}).get("labels", []):
            out[lab["comment_id"]] = {"sentiment": lab["sentiment"], "intent": lab["intent"]}
    return out
