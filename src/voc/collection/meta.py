"""Instagram (F002) and Facebook Page (F003) via the Meta Graph API."""
from __future__ import annotations

from typing import Iterator

from voc.collection.base import Connector, record
from voc.collection.http import call

GRAPH = "https://graph.facebook.com/v25.0"


class _Graph(Connector):
    def pages(self, path: str, token: str, **params) -> Iterator[dict]:
        url = f"{GRAPH}/{path}"
        params = {**params, "limit": 50}
        headers = {"Authorization": f"Bearer {token}"}
        while url:
            data = call(url, params=params, headers=headers, session=self.session)
            yield from data.get("data", [])
            url, params = data.get("paging", {}).get("next"), None


class InstagramConnector(_Graph):
    platform = "instagram"
    required_settings = ("IG_USER_ID", "FB_PAGE_TOKEN")

    def _fetch_all(self):
        user, token = self.setting("IG_USER_ID"), self.setting("FB_PAGE_TOKEN")
        for media in self.pages(f"{user}/media", token, fields="id,caption,media_type,timestamp"):
            for c in self.pages(f"{media['id']}/comments", token, fields="id,text,timestamp,like_count,from"):
                yield record("instagram", media["id"], c["id"], c.get("timestamp"), c.get("text", ""),
                             author_id=(c.get("from") or {}).get("id"), raw=c)
                for x in self.pages(f"{c['id']}/replies", token, fields="id,text,timestamp,from"):
                    yield record("instagram", media["id"], x["id"], x.get("timestamp"), x.get("text", ""),
                                 c["id"], author_id=(x.get("from") or {}).get("id"), raw=x)


class FacebookConnector(_Graph):
    platform = "facebook"
    required_settings = ("FB_PAGE_ID", "FB_PAGE_TOKEN")

    def _fetch_all(self):
        page, token = self.setting("FB_PAGE_ID"), self.setting("FB_PAGE_TOKEN")
        for post in self.pages(f"{page}/published_posts", token, fields="id"):
            for c in self.pages(f"{post['id']}/comments", token, filter="stream",
                                fields="id,message,created_time,parent{id},from{id}"):
                yield record("facebook", post["id"], c["id"], c.get("created_time"), c.get("message", ""),
                             (c.get("parent") or {}).get("id", ""), author_id=(c.get("from") or {}).get("id"),
                             raw=c)
