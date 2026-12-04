"""HTTP helper with retry/backoff on 429/5xx (kept from the starter script)."""
from __future__ import annotations

import time

import requests


class ApiError(RuntimeError):
    pass


def call(url: str, method: str = "GET", session: requests.Session | None = None, retries: int = 5, **kw) -> dict:
    s = session or requests
    r = None
    for attempt in range(retries):
        r = s.request(method, url, timeout=30, **kw)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(min(2 ** attempt * 5, 60))
            continue
        break
    if r is None or not r.ok:
        # The URL is left out on purpose: it can contain tokens.
        code = r.status_code if r is not None else "?"
        raise ApiError(f"HTTP {code}: {(r.text if r is not None else '')[:300]}")
    return r.json()
