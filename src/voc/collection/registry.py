from __future__ import annotations

from voc.collection.base import Connector
from voc.collection.google import GoogleReviewsConnector
from voc.collection.meta import FacebookConnector, InstagramConnector
from voc.collection.x_linkedin import LinkedInConnector, XConnector

CONNECTORS: dict[str, type[Connector]] = {
    "instagram": InstagramConnector,
    "facebook": FacebookConnector,
    "google": GoogleReviewsConnector,
    "x": XConnector,
    "linkedin": LinkedInConnector,
}
MVP_PLATFORMS = ("instagram", "facebook", "google")


def get_connector(platform: str, tenant_id: str | None = None, **kw) -> Connector:
    try:
        return CONNECTORS[platform](tenant_id=tenant_id, **kw)
    except KeyError:
        raise ValueError(f"unknown platform {platform!r}; choose from {sorted(CONNECTORS)}") from None
