"""Topic modelling (F019).

MVP: TF-IDF (word 1-2 grams, Hindi/Hinglish/English stop words) + NMF, per tenant.
Small data (Risks #2) is handled with a volume-based topic count and a minimum size.
Set VOC_TOPIC_BACKEND=bertopic (needs the `ml` extra) for multilingual BERTopic.
Emoji-only reactions get their own topic (-1) because they carry no words.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from voc.nlp.clean import tokens
from voc.nlp.lexicon import HINGLISH_MARKERS

STOP = sorted(set(ENGLISH_STOP_WORDS) | HINGLISH_MARKERS - {"khana", "mazedaar", "swaad", "ganda", "mehenga",
                                                             "sasta", "der", "jaldi", "kam", "pyara", "pyari",
                                                             "mast", "bachcha"}
              | {"bhi", "hi", "ni", "na", "ok", "okay", "pls", "plz", "please", "u", "ur", "r", "im", "ive",
                 "dont", "didnt", "it's", "really", "just", "got", "get", "went", "came", "will", "also"}
              # Hindi (Devanagari) function words
              | {"और", "था", "थी", "थे", "है", "हैं", "का", "की", "के", "को", "में", "से", "ये", "यह", "वो", "वह",
                 "भी", "तो", "ही", "पर", "कि", "गया", "गई", "हो", "एक", "आ", "जा", "रहा", "रही", "कर"})
REACTION_TOPIC = -1


def _tok(text: str) -> list[str]:
    return [t for t in tokens(text) if len(t) >= 2]


@dataclass
class TopicModelResult:
    assignments: list[int]          # topic id per document
    topics: dict[int, dict]         # topic id -> {"keywords": [...], "size": n}
    model_version: str


def n_topics_for(n_docs: int) -> int:
    return int(min(12, max(2, round(n_docs / 15))))


def fit_topics(docs: list[str], is_reaction: list[bool], seed: int = 42) -> TopicModelResult:
    if os.getenv("VOC_TOPIC_BACKEND") == "bertopic":
        return _fit_bertopic(docs, is_reaction)
    idx = [i for i, (d, r) in enumerate(zip(docs, is_reaction)) if not r and d.strip()]
    assign = [REACTION_TOPIC] * len(docs)
    topics: dict[int, dict] = {}
    n_react = sum(1 for a in is_reaction if a)
    if n_react:
        topics[REACTION_TOPIC] = {"keywords": ["emoji", "reaction"], "size": n_react}
    if not idx:
        return TopicModelResult(assign, topics, "nmf-v1")
    texts = [docs[i] for i in idx]
    try:
        vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2 if len(texts) >= 30 else 1, max_df=0.6 if len(texts) >= 30 else 1.0,
                              stop_words=STOP, tokenizer=_tok, token_pattern=None, sublinear_tf=True)
        X = vec.fit_transform(texts)
    except ValueError:   # empty vocabulary
        for i in idx:
            assign[i] = 0
        topics[0] = {"keywords": [], "size": len(idx)}
        return TopicModelResult(assign, topics, "nmf-v1")
    vocab = np.array(vec.get_feature_names_out())
    k = min(n_topics_for(len(texts)), X.shape[0], X.shape[1])
    if k < 2:
        top = np.asarray(X.sum(axis=0)).ravel().argsort()[::-1][:8]
        for i in idx:
            assign[i] = 0
        topics[0] = {"keywords": vocab[top].tolist(), "size": len(idx)}
        return TopicModelResult(assign, topics, "nmf-v1")
    nmf = NMF(n_components=k, random_state=seed, init="nndsvda", max_iter=500)
    W = nmf.fit_transform(X)
    labels = W.argmax(axis=1)
    labels[W.max(axis=1) == 0] = k  # documents with no vocabulary -> 'other'
    for j, i in enumerate(idx):
        assign[i] = int(labels[j])
    for t in range(k):
        size = int((labels == t).sum())
        if size:
            topics[t] = {"keywords": vocab[nmf.components_[t].argsort()[::-1][:8]].tolist(), "size": size}
    if (labels == k).any():
        topics[k] = {"keywords": [], "size": int((labels == k).sum())}
    return TopicModelResult(assign, topics, f"nmf-v1-k{k}")


def _fit_bertopic(docs: list[str], is_reaction: list[bool]) -> TopicModelResult:  # pragma: no cover
    from bertopic import BERTopic  # noqa: PLC0415
    from sentence_transformers import SentenceTransformer  # noqa: PLC0415

    idx = [i for i, r in enumerate(is_reaction) if not r]
    model = BERTopic(embedding_model=SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2"),
                     min_topic_size=max(3, len(idx) // 50))
    labels, _ = model.fit_transform([docs[i] for i in idx])
    assign = [REACTION_TOPIC] * len(docs)
    for j, i in enumerate(idx):
        assign[i] = int(labels[j])
    topics = {int(t): {"keywords": [w for w, _ in model.get_topic(t)][:8], "size": int(c)}
              for t, c in model.get_topic_freq().values}
    if any(is_reaction):
        topics[REACTION_TOPIC] = {"keywords": ["emoji", "reaction"], "size": sum(is_reaction)}
    return TopicModelResult(assign, topics, "bertopic-v1")


def keyword_label(keywords: list[str]) -> str:
    """Fallback topic name when no LLM is configured."""
    chosen: list[str] = []
    seen: set[str] = set()
    for k in keywords:
        words = set(k.split())
        if words & seen:
            continue
        chosen.append(k)
        seen |= words
        if len(chosen) == 3:
            break
    return ", ".join(chosen).title() if chosen else "Other"
