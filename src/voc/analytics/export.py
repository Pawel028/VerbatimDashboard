"""CSV export (F040) with the starter's formula-injection guard re-applied."""
from __future__ import annotations

import pandas as pd

from voc.security.privacy import mask_pii

EXPORT_COLUMNS = ["created_at", "platform", "text", "rating", "sentiment", "intent", "language", "dimensions",
                  "topic_label", "comment_id", "post_id", "parent_id", "is_synthetic"]


def guard(value):
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def to_csv(v: pd.DataFrame, mask: bool = False) -> str:
    out = v[[c for c in EXPORT_COLUMNS if c in v.columns]].copy()
    out["dimensions"] = out["dimensions"].apply(lambda d: "; ".join(d) if isinstance(d, list) else "")
    if mask:
        out["text"] = out["text"].map(mask_pii)
    for col in out.columns:
        out[col] = out[col].map(guard)
    return out.to_csv(index=False)
