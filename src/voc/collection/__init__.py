"""M1 Data Collection & Connectors.

Refactor of the starter collect_comments.py (F001): one connector class per platform
with a common interface `fetch(since) -> Iterator[dict]`, official APIs only.
"""
from voc.collection.base import Connector  # noqa: F401
from voc.collection.registry import CONNECTORS, get_connector  # noqa: F401
