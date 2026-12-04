"""Alert delivery interface. Only a console sink in the MVP; add Slack/email sinks in Phase 2."""
from __future__ import annotations

import json
from typing import Protocol


class Sink(Protocol):
    def send(self, tenant_id: str, alerts: list[dict]) -> None: ...


class ConsoleSink:
    def send(self, tenant_id: str, alerts: list[dict]) -> None:
        for a in alerts:
            print(json.dumps({"tenant": tenant_id, **a}, ensure_ascii=False))
