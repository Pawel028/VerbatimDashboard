"""Text cleaning (F016): keep the original, produce a normalised copy for models."""
from __future__ import annotations

import re
import unicodedata

import emoji

from voc.nlp.lexicon import HINGLISH_VARIANTS

URL = re.compile(r"https?://\S+|www\.\S+")
MENTION = re.compile(r"(?<![\w.])@[\w.]+")
HASHTAG = re.compile(r"#(\w+)")
REPEAT = re.compile(r"(\w)\1{2,}")           # sooooo -> soo
SPACES = re.compile(r"\s+")
# Letters plus Devanagari combining marks (matras are not \w in Python).
WORD = re.compile(r"(?:[^\W\d_]|[\u0900-\u0963\u0970-\u097F])+(?:'[^\W\d_]+)?", re.UNICODE)
CLAUSE = re.compile(r"[,.!?;:\n।]+|\s(?:but|lekin|par|magar|however|though)\s", re.I)


def split_hashtag(tag: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tag)


def normalise_hinglish(text: str) -> str:
    out = text
    for variant, canon in HINGLISH_VARIANTS.items():
        out = re.sub(rf"\b{re.escape(variant)}\b", canon, out, flags=re.IGNORECASE)
    return out


def clean_text(text: str, demojize: bool = True) -> str:
    """NFC, drop URLs/@mentions, split hashtags, squash letter runs, emoji -> words, lowercase."""
    t = unicodedata.normalize("NFC", text or "")
    t = URL.sub(" ", t)
    t = MENTION.sub(" ", t)
    t = HASHTAG.sub(lambda m: " " + split_hashtag(m.group(1)) + " ", t)
    t = REPEAT.sub(r"\1\1", t)
    if demojize:
        t = emoji.demojize(t, delimiters=(" ", " ")).replace("_", " ")
    t = normalise_hinglish(t.lower())
    return SPACES.sub(" ", t).strip()


def text_only(text: str) -> str:
    """Cleaned text without emoji words - used for topics and keyword matching."""
    t = clean_text(emoji.replace_emoji(text or "", replace=" "), demojize=False)
    return t


def tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())
