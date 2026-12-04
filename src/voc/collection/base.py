"""Connector contract shared by every platform."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Iterator

import requests

from voc.security.secrets import secret
from voc.storage.normalize import parse_ts


def record(platform: str, post_id, comment_id, created, text, parent="", rating="", reply="",
           author_id=None, raw=None) -> dict:
    """One row in the starter CSV layout (+ author id for hashing and the raw payload)."""
    return {"platform": platform, "post_id": post_id, "comment_id": comment_id, "parent_id": parent or "",
            "created_at": created, "text": text or "", "rating": rating or "", "reply_text": reply or "",
            "author_id": author_id, "raw": raw}


class Connector(ABC):
    platform: str = ""
    required_settings: tuple[str, ...] = ()

    def __init__(self, tenant_id: str | None = None, session: requests.Session | None = None):
        self.tenant_id = tenant_id
        self.session = session or requests.Session()

    def setting(self, name: str, required: bool = True) -> str | None:
        return secret(name, self.tenant_id, required)

    def configured(self) -> bool:
        return all(secret(n, self.tenant_id, required=False) for n in self.required_settings)

    @abstractmethod
    def _fetch_all(self) -> Iterator[dict]: ...

    def fetch(self, since: datetime | None = None) -> Iterator[dict]:
        """Yield records created after `since` (incremental sync, F006).

        Platforms list newest first, so a parent's replies are still checked even
        when the parent itself is older than `since`.
        """
        for rec in self._fetch_all():
            created = parse_ts(rec.get("created_at"))
            if since is None or created is None or created > since:
                yield rec
