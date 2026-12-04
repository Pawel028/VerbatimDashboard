"""Thin Claude client: structured JSON output, PII masking happens before this layer.

Model: VOC_LLM_MODEL (default claude-opus-5-5). Server-side refusal fallbacks are enabled.
Token usage is accumulated per tenant so cost per 1,000 verbatims can be tracked (F027, KPIs).
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from functools import lru_cache

from voc.settings import get_settings

log = logging.getLogger(__name__)
USAGE: dict[str, dict[str, int]] = defaultdict(lambda: {"input_tokens": 0, "output_tokens": 0, "calls": 0})


class LLMUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _client():
    try:
        import anthropic  # noqa: PLC0415
    except ImportError as e:  # pragma: no cover
        raise LLMUnavailable("install the llm extra: pip install .[llm]") from e
    return anthropic.Anthropic()


def enabled() -> bool:
    return get_settings().llm_enabled


def structured(system: str, user: str, schema: dict, tenant_id: str = "-", effort: str = "low",
               max_tokens: int = 4000) -> dict | None:
    """Return JSON matching `schema`, or None if the LLM is off, refused or failed."""
    if not enabled():
        return None
    import anthropic  # noqa: PLC0415

    try:
        resp = _client().beta.messages.create(
            model=get_settings().llm_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.RateLimitError:
        log.warning("LLM rate limited after retries")
        return None
    except anthropic.APIStatusError as e:
        log.warning("LLM error %s: %s", e.status_code, e.message)
        return None
    except anthropic.APIConnectionError:
        log.warning("LLM connection failed")
        return None
    u = USAGE[tenant_id]
    u["calls"] += 1
    u["input_tokens"] += getattr(resp.usage, "input_tokens", 0) or 0
    u["output_tokens"] += getattr(resp.usage, "output_tokens", 0) or 0
    if resp.stop_reason == "refusal":
        return None
    text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), None)
    try:
        return json.loads(text) if text else None
    except json.JSONDecodeError:
        return None
