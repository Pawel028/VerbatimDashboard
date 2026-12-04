"""Multilingual sentiment (F018) and simple emotion (F021).

Baseline: lexicon + emoji scorer with negation and intensifiers, works on code-mixed text and
returns a confidence. Optional transformer backend (VOC_SENTIMENT_BACKEND=transformers,
needs the `ml` extra). Low-confidence results can be re-scored by the LLM (M4).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache

from voc.nlp.clean import CLAUSE, text_only, tokens
from voc.nlp.emoji_lex import emoji_score
from voc.nlp.lexicon import INTENSIFIERS, NEGATIVE, NEGATORS, POSITIVE

LEXICON = {**POSITIVE, **NEGATIVE}
PHRASES = sorted((k for k in LEXICON if " " in k), key=len, reverse=True)
EMOTION_WORDS = {"anger": {"angry", "rude", "badtameez", "worst", "pathetic", "cheated", "scam", "ghatiya"},
                 "frustration": {"slow", "late", "waited", "delay", "der", "intezaar", "cold", "missing"},
                 "disgust": {"dirty", "ganda", "cockroach", "hair", "disgusting", "unhygienic", "smelly"},
                 "joy": {"amazing", "awesome", "mast", "badhiya", "mazedaar", "zabardast", "enjoyed", "happy"},
                 "love": {"love", "loved", "pyara", "pyari", "lovely"},
                 "sadness": {"disappointed", "disappointing", "sad"}}
THRESHOLD = 0.15


@dataclass
class SentimentResult:
    label: str           # positive | neutral | negative
    score: float         # -1..1
    confidence: float    # 0..1
    emotion: str | None = None
    model: str = "lexicon-v1"


def _label(score: float) -> str:
    return "positive" if score > THRESHOLD else "negative" if score < -THRESHOLD else "neutral"


def _clause_hits(clause: str) -> tuple[list[float], list[str]]:
    t = " " + clause.strip() + " "
    hits: list[float] = []
    # Multi-word phrases first, then remove them so words aren't double counted.
    for p in PHRASES:
        if f" {p} " in t:
            neg = any(f" {n} {p} " in t for n in NEGATORS)
            hits.append(-LEXICON[p] * 0.8 if neg else LEXICON[p])
            t = t.replace(f" {p} ", " ")
    toks = tokens(t)
    for i, w in enumerate(toks):
        if w not in LEXICON:
            continue
        s = LEXICON[w]
        # English negates before the word ('not good'); Hindi after it ('accha nahi').
        window = toks[max(0, i - 2):i] + toks[i + 1:i + 3]
        if any(n in window for n in NEGATORS):
            s = -s * 0.8
        if i > 0 and toks[i - 1] in INTENSIFIERS:
            s *= INTENSIFIERS[toks[i - 1]]
        hits.append(max(-1.0, min(1.0, s)))
    return hits, toks


def lexicon_sentiment(text: str) -> SentimentResult:
    hits: list[float] = []
    toks: list[str] = []
    for clause in CLAUSE.split(text_only(text)):
        h, t = _clause_hits(clause)
        hits += h
        toks += t
    e_score, e_emotion, n_emoji = emoji_score(text)
    parts = list(hits)
    if e_score is not None:
        parts.append(e_score)  # emojis count as one combined signal
    if not parts:
        return SentimentResult("neutral", 0.0, 0.35 if toks else 0.2, None)
    score = max(-1.0, min(1.0, sum(parts) / len(parts)))
    # Mixed signals lower confidence; more evidence raises it.
    agree = sum(1 for p in parts if (p > 0) == (score > 0)) / len(parts)
    conf = min(0.95, 0.45 + 0.1 * len(parts) + 0.3 * abs(score)) * (0.6 + 0.4 * agree)
    emotion = e_emotion
    if emotion is None:
        tokset = set(toks)
        emotion = next((emo for emo, words in EMOTION_WORDS.items() if tokset & words), None)
    return SentimentResult(_label(score), round(score, 3), round(conf, 3), emotion)


class TransformerSentiment:
    """Multilingual XLM-R sentiment (cardiffnlp). Loaded lazily; needs `pip install .[ml]`."""
    model_name = os.getenv("VOC_SENTIMENT_MODEL", "cardiffnlp/twitter-xlm-roberta-base-sentiment")

    @lru_cache(maxsize=1)
    def _pipe(self):
        from transformers import pipeline  # noqa: PLC0415
        return pipeline("sentiment-analysis", model=self.model_name, top_k=None)

    def __call__(self, text: str) -> SentimentResult:
        base = lexicon_sentiment(text)
        scores = {d["label"].lower(): d["score"] for d in self._pipe()(text[:512])[0]}
        pos, neg = scores.get("positive", 0), scores.get("negative", 0)
        label = max(scores, key=scores.get)
        return SentimentResult(label, round(pos - neg, 3), round(max(scores.values()), 3), base.emotion,
                               model=f"xlmr:{self.model_name.split('/')[-1]}")


def get_sentiment_fn():
    if os.getenv("VOC_SENTIMENT_BACKEND", "lexicon") == "transformers":
        return TransformerSentiment()
    return lexicon_sentiment


_NUMBER = re.compile(r"\d")
