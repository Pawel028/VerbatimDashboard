"""Language & script detection (F017): en / hi (Devanagari) / hi-Latn (Hinglish) / emoji / other."""
from __future__ import annotations

import re

from voc.nlp.clean import text_only, tokens
from voc.nlp.emoji_lex import is_emoji_only
from voc.nlp.lexicon import ENGLISH_MARKERS, HINGLISH_MARKERS

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
LATIN = re.compile(r"[A-Za-z]")


def detect_language(text: str) -> tuple[str, str]:
    """Return (language, script). Rule-based; swap for fastText/lingua behind this function."""
    if not text or not text.strip():
        return "und", "none"
    if is_emoji_only(text):
        return "emoji", "emoji"
    t = text_only(text)
    deva = len(DEVANAGARI.findall(t))
    latin = len(LATIN.findall(t))
    if deva and deva >= latin:
        return "hi", "Deva"
    toks = tokens(t)
    if not toks:
        return "und", "none"
    hi = sum(1 for w in toks if w in HINGLISH_MARKERS)
    en = sum(1 for w in toks if w in ENGLISH_MARKERS)
    if deva and latin:
        return "hi-en", "mixed"
    if hi >= 1 and hi >= en * 0.6:
        return "hi-Latn", "Latn"
    if en >= 1 or (latin and not hi):
        # One-word or unknown Latin text defaults to English.
        return "en", "Latn"
    return "other", "Latn" if latin else "other"
