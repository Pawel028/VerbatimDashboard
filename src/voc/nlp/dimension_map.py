"""Hybrid dimension mapping (F024): keyword/synonym match, then similarity to seed examples.

Low-confidence comments are left 'Unclassified' here; the pipeline can pass them to the LLM
zero-shot classifier (M4, F027). Polarity = the comment's sentiment (ABSA comes in Phase 2).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from voc.dimensions.taxonomy import Dimension, Taxonomy
from voc.nlp.clean import normalise_hinglish, text_only

SIM_THRESHOLD = 0.32


@dataclass
class DimensionHit:
    dimension: str
    sub_dimension: str
    confidence: float
    method: str


class DimensionMapper:
    def __init__(self, taxonomy: Taxonomy):
        self.taxonomy = taxonomy
        self._patterns: list[tuple[Dimension, re.Pattern]] = []
        for d in taxonomy.dimensions:
            words = sorted({normalise_hinglish(k.lower()) for k in d.keywords}, key=len, reverse=True)
            if words:
                self._patterns.append((d, re.compile(r"(?<!\w)(" + "|".join(map(re.escape, words)) + r")(?!\w)")))
        seeds = [" ".join([d.definition, *d.examples, *d.keywords]) for d in taxonomy.dimensions]
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self._seed_m = self._vec.fit_transform([text_only(s) for s in seeds]) if seeds else None

    def map(self, text: str) -> list[DimensionHit]:
        t = text_only(text)
        if not t:
            return []
        hits: dict[str, DimensionHit] = {}
        for d, pat in self._patterns:
            n = len(pat.findall(t))
            if n:
                hits[d.key] = DimensionHit(d.name, d.sub_dimension, min(0.95, 0.7 + 0.1 * n), "keyword")
        if hits or self._seed_m is None:
            return list(hits.values())
        sims = cosine_similarity(self._vec.transform([t]), self._seed_m).ravel()
        best = int(sims.argmax())
        if sims[best] >= SIM_THRESHOLD:
            d = self.taxonomy.dimensions[best]
            return [DimensionHit(d.name, d.sub_dimension, round(float(sims[best]), 3), "similarity")]
        return []
