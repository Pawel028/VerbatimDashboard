from datetime import datetime, timezone

from voc.collection.meta import InstagramConnector


class FakeResp:
    def __init__(self, data):
        self._d, self.status_code, self.ok, self.text = data, 200, True, ""

    def json(self):
        return self._d


class FakeSession:
    """Replays recorded Graph API pages keyed by path."""
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def request(self, method, url, **kw):
        self.calls.append(url)
        key = url.split("v25.0/")[-1]
        return FakeResp(self.pages.get(key, {"data": []}))


def test_instagram_incremental(monkeypatch):
    monkeypatch.setenv("IG_USER_ID", "u1")
    monkeypatch.setenv("FB_PAGE_TOKEN", "placeholder")
    s = FakeSession({
        "u1/media": {"data": [{"id": "m1"}], "paging": {"next": "https://graph.facebook.com/v25.0/u1/media2"}},
        "u1/media2": {"data": [{"id": "m2"}]},
        "m1/comments": {"data": [{"id": "c1", "text": "old", "timestamp": "2023-01-01T00:00:00+0000"},
                                 {"id": "c2", "text": "new", "timestamp": "2023-06-01T00:00:00+0000"}]},
        "c1/replies": {"data": [{"id": "r1", "text": "reply", "timestamp": "2023-07-01T00:00:00+0000"}]},
    })
    conn = InstagramConnector("t1", session=s)
    assert conn.configured()
    got = list(conn.fetch(since=datetime(2023, 3, 1, tzinfo=timezone.utc)))
    assert sorted(g["comment_id"] for g in got) == ["c2", "r1"]   # c1 is older than since; its new reply is kept
    assert next(g for g in got if g["comment_id"] == "r1")["parent_id"] == "c1"
    assert not any("placeholder" in u for u in s.calls)   # token goes in a header, never the URL
