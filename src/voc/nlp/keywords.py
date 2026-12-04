"""Phrase extraction for the 'Word/phrase view' (Dashboard spec), c-TF-IDF style per sentiment."""
from __future__ import annotations

import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer

from voc.nlp.topics import STOP, _tok


def top_phrases(texts: pd.Series, labels: pd.Series, n: int = 15) -> pd.DataFrame:
    """Phrases most over-represented in each sentiment group, with counts."""
    df = pd.DataFrame({"text": texts.fillna(""), "label": labels})
    df = df[df["text"].str.strip() != ""]
    if df.empty:
        return pd.DataFrame(columns=["label", "phrase", "count", "lift"])
    try:
        vec = CountVectorizer(ngram_range=(1, 2), stop_words=STOP, min_df=1,
                              tokenizer=_tok, token_pattern=None)
        X = vec.fit_transform(df["text"])
    except ValueError:
        return pd.DataFrame(columns=["label", "phrase", "count", "lift"])
    vocab = vec.get_feature_names_out()
    total = (X.sum(axis=0).A1 + 1) / (X.sum() + len(vocab))
    rows = []
    for lab in df["label"].unique():
        m = (df["label"] == lab).values
        counts = X[m].sum(axis=0).A1
        freq = (counts + 1) / (counts.sum() + len(vocab))
        lift = freq / total
        for j in (lift * (counts >= 2)).argsort()[::-1][:n]:
            if counts[j] >= 2:
                rows.append({"label": lab, "phrase": vocab[j], "count": int(counts[j]), "lift": round(float(lift[j]), 2)})
    return pd.DataFrame(rows)
