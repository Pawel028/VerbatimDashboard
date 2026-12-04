"""Author hashing and PII masking (F048, Security sheet rows 6-7)."""
from __future__ import annotations

import hashlib
import hmac
import os
import re

_PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    # Indian mobile numbers (+91 optional) and generic long digit runs
    ("PHONE", re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b")),
    ("PHONE", re.compile(r"\b\d[\d\s-]{8,}\d\b")),
    ("MENTION", re.compile(r"(?<![\w.])@[\w.]{2,30}")),
    ("URL", re.compile(r"https?://\S+|www\.\S+")),
]


def mask_pii(text: str) -> str:
    """Replace emails, phone numbers, @handles and URLs with placeholders.

    Used before any text leaves the platform (LLM calls, exports).
    """
    if not text:
        return text
    for label, pattern in _PATTERNS:
        text = pattern.sub(f"[{label}]", text)
    return text


def hash_author(author_id: str | None) -> str | None:
    """Salted HMAC of a platform author id so no raw identity is stored."""
    if not author_id:
        return None
    salt = os.getenv("VOC_AUTHOR_SALT", "dev-only-salt").encode()
    return hmac.new(salt, author_id.encode(), hashlib.sha256).hexdigest()[:16]
