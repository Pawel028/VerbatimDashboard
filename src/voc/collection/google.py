"""Google Business Profile reviews (F004): star rating, comment, owner reply."""
from __future__ import annotations

from voc.collection.base import Connector, record
from voc.collection.http import call
from voc.storage.normalize import parse_rating


class GoogleReviewsConnector(Connector):
    platform = "google"
    required_settings = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN",
                         "GOOGLE_ACCOUNT_ID", "GOOGLE_LOCATION_ID")

    def _token(self) -> str:
        return call("https://oauth2.googleapis.com/token", "POST", session=self.session, data={
            "client_id": self.setting("GOOGLE_CLIENT_ID"),
            "client_secret": self.setting("GOOGLE_CLIENT_SECRET"),
            "refresh_token": self.setting("GOOGLE_REFRESH_TOKEN"),
            "grant_type": "refresh_token"})["access_token"]

    def _fetch_all(self):
        token = self._token()
        account = self.setting("GOOGLE_ACCOUNT_ID")
        # Multi-location: comma-separated GOOGLE_LOCATION_ID
        for loc in self.setting("GOOGLE_LOCATION_ID").split(","):
            location = f"accounts/{account}/locations/{loc.strip()}"
            params = {"pageSize": 50}
            while True:
                data = call(f"https://mybusiness.googleapis.com/v4/{location}/reviews", params=params,
                            headers={"Authorization": f"Bearer {token}"}, session=self.session)
                for r in data.get("reviews", []):
                    rec = record("google", location, r["reviewId"], r.get("createTime"), r.get("comment", ""),
                                 rating=parse_rating(r.get("starRating")),
                                 reply=(r.get("reviewReply") or {}).get("comment", ""),
                                 author_id=(r.get("reviewer") or {}).get("displayName"), raw=None)
                    rec["location_id"] = loc.strip()
                    yield rec
                if not data.get("nextPageToken"):
                    break
                params["pageToken"] = data["nextPageToken"]
