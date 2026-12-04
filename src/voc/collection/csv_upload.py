"""CSV / Excel upload connector (F008) - also reads the starter's comments_*.csv files."""
from __future__ import annotations

import csv
import glob
from pathlib import Path
from typing import Iterator

from voc.collection.base import record


def read_csv(path: str | Path, mapping: dict[str, str] | None = None, platform: str | None = None) -> Iterator[dict]:
    """Yield records from a CSV. `mapping` maps our field -> column name in the file.

    Starter files (utf-8-sig, starter columns) need no mapping.
    """
    mapping = mapping or {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for i, row in enumerate(csv.DictReader(f)):
            get = lambda k: row.get(mapping.get(k, k), "")  # noqa: E731
            cid = get("comment_id") or f"{Path(path).stem}-{i}"
            yield record(platform or get("platform") or "upload", get("post_id"), cid, get("created_at"),
                         get("text"), get("parent_id"), get("rating"), get("reply_text"))


def read_many(pattern: str) -> Iterator[tuple[str, dict]]:
    for path in sorted(glob.glob(pattern)):
        for rec in read_csv(path):
            yield Path(path).name, rec
