"""X and LinkedIn connectors, productised from the starter (F009, Phase 3)."""
from __future__ import annotations

import os
import time
from urllib.parse import quote

from voc.collection.base import Connector, record
from voc.collection.http import call


class XConnector(Connector):
    platform = "x"
    required_settings = ("X_HANDLE", "X_BEARER_TOKEN")

    def _fetch_all(self):
        handle = self.setting("X_HANDLE").lstrip("@")
        headers = {"Authorization": f"Bearer {self.setting('X_BEARER_TOKEN')}"}
        scope = os.getenv("X_SEARCH", "recent")  # 'recent' = last 7 days
        params = {"query": f"to:{handle} is:reply", "max_results": 100,
                  "tweet.fields": "created_at,conversation_id,referenced_tweets,author_id"}
        if scope == "all":
            params["start_time"] = os.getenv("X_START", "2025-01-01T00:00:00Z")
        count, cap = 0, int(os.getenv("X_MAX", "500"))  # per-tenant cost cap
        while count < cap:
            data = call(f"https://api.x.com/2/tweets/search/{scope}", params=params, headers=headers,
                        session=self.session)
            for t in data.get("data", []):
                parent = next((p["id"] for p in t.get("referenced_tweets", []) if p["type"] == "replied_to"), "")
                yield record("x", t.get("conversation_id"), t["id"], t.get("created_at"), t["text"], parent,
                             author_id=t.get("author_id"))
                count += 1
            token = data.get("meta", {}).get("next_token")
            if not token:
                break
            params["next_token"] = token
            time.sleep(1.1)


class LinkedInConnector(Connector):
    platform = "linkedin"
    required_settings = ("LINKEDIN_ORG_ID", "LINKEDIN_TOKEN", "LINKEDIN_VERSION")

    def _fetch_all(self):
        org = f"urn:li:organization:{self.setting('LINKEDIN_ORG_ID')}"
        headers = {"Authorization": f"Bearer {self.setting('LINKEDIN_TOKEN')}",
                   "LinkedIn-Version": self.setting("LINKEDIN_VERSION"), "X-Restli-Protocol-Version": "2.0.0"}

        def pages(url):
            start = 0
            while True:
                sep = "&" if "?" in url else "?"
                items = call(f"{url}{sep}start={start}&count=50", headers=headers,
                             session=self.session).get("elements", [])
                yield from items
                if len(items) < 50:
                    break
                start += 50

        base = "https://api.linkedin.com/rest"
        for post in pages(f"{base}/posts?q=author&author={quote(org, safe='')}"):
            for c in pages(f"{base}/socialActions/{quote(post['id'], safe='')}/comments"):
                ms = c.get("created", {}).get("time")
                yield record("linkedin", post["id"], c.get("id"), ms, c.get("message", {}).get("text", ""),
                             author_id=c.get("actor"))
