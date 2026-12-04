"""Spam / bot / irrelevant filter (F022). Spam stays searchable but is excluded from scores."""
from __future__ import annotations

import re

from voc.nlp.clean import tokens

PROMO = re.compile(r"(giveaway|follow (me|back|us)|dm (me|for)|check (my|out my) (profile|page|bio)|"
                   r"link in (my )?bio|earn \S+ (daily|per day)|whatsapp me|promo code|free followers|"
                   r"crypto|bitcoin|forex|investment plan|collab\?|send dm)", re.I)
URL = re.compile(r"https?://|www\.", re.I)
MENTION = re.compile(r"@[\w.]+")


def is_spam(text: str) -> bool:
    t = text or ""
    if PROMO.search(t):
        return True
    if len(URL.findall(t)) >= 1 and len(tokens(t)) < 12:
        return True
    rest = MENTION.sub("", t).strip()
    if MENTION.search(t) and not rest:   # tag-only comment
        return True
    toks = tokens(t)
    if len(toks) >= 6 and len(set(toks)) / len(toks) < 0.3:  # repeated text
        return True
    return False
