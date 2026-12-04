"""Map raw connector rows / starter CSVs to the unified schema (Architecture step 3)."""
from __future__ import annotations

from datetime import datetime, timezone

GOOGLE_STARS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}
STARTER_FIELDS = ["platform", "post_id", "comment_id", "parent_id", "created_at", "text", "rating", "reply_text"]


def parse_ts(value) -> datetime | None:
    """Parse platform timestamps (ISO 8601 with Z, +0000 or +00:00, or epoch ms) to aware UTC."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        dt = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
    else:
        s = str(value).strip().replace("Z", "+00:00")
        # +0000 -> +00:00 (Graph API style)
        if len(s) > 5 and s[-5] in "+-" and s[-4:].isdigit():
            s = s[:-2] + ":" + s[-2:]
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_rating(value) -> int | None:
    """Google 'FIVE' -> 5; numbers kept; blanks -> None (F004 acceptance)."""
    if value in (None, ""):
        return None
    if isinstance(value, str):
        v = value.strip().upper()
        if v in GOOGLE_STARS:
            return GOOGLE_STARS[v]
        try:
            value = float(v)
        except ValueError:
            return None
    r = int(round(float(value)))
    return r if 1 <= r <= 5 else None


def unguard(text: str | None) -> str:
    """Undo the starter's CSV formula-injection guard (leading apostrophe) for storage.

    The guard is re-applied on every CSV export (see analytics.export).
    """
    if not text:
        return ""
    if text.startswith("'") and len(text) > 1 and text[1] in "=+-@":
        return text[1:]
    return text


def normalize_row(row: dict, tenant_id: str, source_file: str | None = None,
                  is_synthetic: bool = False) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "tenant_id": tenant_id,
        "platform": (row.get("platform") or "upload").strip().lower(),
        "comment_id": str(row["comment_id"]).strip(),
        "post_id": (str(row.get("post_id") or "").strip() or None),
        "parent_id": (str(row.get("parent_id") or "").strip() or None),
        "created_at": parse_ts(row.get("created_at")),
        "text": unguard(row.get("text")),
        "rating": parse_rating(row.get("rating")),
        "reply_text": unguard(row.get("reply_text")) or None,
        "author_hash": row.get("author_hash"),
        "location_id": row.get("location_id") or None,
        "ingested_at": now,
        "source_file": source_file,
        "is_synthetic": bool(row.get("is_synthetic", is_synthetic)),
        "raw": row.get("raw"),
    }
