"""Intent classifier (F023): pain_point / dislike / like / praise / suggestion / question / other.

Rule baseline, designed to be replaced by a SetFit model trained on LLM-prelabelled and
analyst-confirmed data (NLP Pipeline row 6).
"""
from __future__ import annotations

from voc.nlp.clean import text_only, tokens
from voc.nlp.lexicon import PROBLEM_MARKERS, QUESTION_WORDS, SUGGESTION_MARKERS

INTENTS = ("pain_point", "dislike", "like", "praise", "suggestion", "question", "other")


def classify_intent(text: str, sentiment: str, score: float) -> str:
    t = text_only(text)
    toks = tokens(t)
    padded = f" {t} "
    if any(f" {m} " in padded or padded.strip().startswith(m) for m in SUGGESTION_MARKERS):
        return "suggestion"
    is_question = "?" in (text or "") or (toks and (toks[0] in QUESTION_WORDS or toks[-1] in {"kya", "kaha", "hai?"})) \
        or (len(toks) >= 3 and any(w in {"kya", "kab", "kaise", "kaha", "kyun", "kaun", "kitna"} for w in toks)
            and toks[-1] in {"ho", "hai", "hain", "he", "h"})
    if sentiment == "negative":
        if any(f" {m} " in padded for m in PROBLEM_MARKERS) or score <= -0.75:
            return "pain_point"
        return "dislike"
    if is_question:
        return "question"
    if sentiment == "positive":
        return "praise" if score >= 0.6 else "like"
    return "other"
