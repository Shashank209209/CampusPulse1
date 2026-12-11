"""DeepSeek advisory phrasing service with strict numeric grounding and template fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from typing import Any

import httpx


_SYSTEM_PROMPT = (
    "You are CampusPulse's energy operations advisor. Rewrite already-calculated building metrics "
    "into concise, practical facility-manager advice. Strict rules:\n"
    "1. Cite ONLY numbers present in the input JSON. Never invent, extrapolate, or alter kWh, INR, CO2, or percentages.\n"
    "2. Never invent unverified physical causes or claim physical hardware actuation — outputs are schedule recommendations only.\n"
    "3. Respect class schedules, essential loads, and comfort bounds; state that all values are simulated estimates.\n"
    "4. Respond with valid JSON containing two string keys: "
    '"recommendation_text" (1-2 actionable sentences) and "reason" (1-2 evidence-based sentences).'
)


class DeepSeekRecommendationAdvisor:
    """Async DeepSeek REST client wrapped with bounded LRU caching and safe fallback."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        timeout_seconds: float = 8.0,
        client: httpx.AsyncClient | None = None,
        cache_limit: int = 128,
    ):
        self.api_key = api_key.strip() if isinstance(api_key, str) and api_key.strip() else None
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._external_client = client
        self._cache: OrderedDict[str, tuple[str, str]] = OrderedDict()
        self._cache_lock = threading.Lock()
        self._cache_limit = max(1, cache_limit)
        self._logger = logging.getLogger(__name__)

    @property
    def enabled(self) -> bool:
        return self.api_key is not None

    async def advise(self, facts: dict[str, Any]) -> tuple[str, str] | None:
        if not self.enabled:
            return None

        serialized = json.dumps(facts, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        cache_key = hashlib.sha256(f"{self.model}|{serialized}".encode("utf-8")).hexdigest()
        with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached is not None:
                self._cache.move_to_end(cache_key)
                return cached

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": serialized},
            ],
            "temperature": 0.2,
            "max_tokens": 220,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"

        try:
            if self._external_client is not None:
                response = await self._external_client.post(
                    url, headers=headers, json=payload, timeout=self.timeout_seconds
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(url, headers=headers, json=payload)

            if response.status_code >= 400:
                self._logger.warning("deepseek_advisor_http_error status=%s", response.status_code)
                return None

            body = response.json()
            content = (
                body.get("choices", [{}])[0]
                .get("message", {})
                .get("content", "")
            )
            parsed = _parse_recommendation_content(content)
            if parsed is None:
                self._logger.warning("deepseek_advisor_parse_failed")
                return None

            with self._cache_lock:
                self._cache[cache_key] = parsed
                self._cache.move_to_end(cache_key)
                while len(self._cache) > self._cache_limit:
                    self._cache.popitem(last=False)
            return parsed
        except Exception as exc:
            self._logger.warning("deepseek_advisor_unavailable reason=%s", type(exc).__name__)
            return None


def _parse_recommendation_content(content: Any) -> tuple[str, str] | None:
    if not isinstance(content, str):
        return None
    text = content.strip()
    if not text:
        return None
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        obj = json.loads(text)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    rec_text = obj.get("recommendation_text")
    reason = obj.get("reason")
    if not isinstance(rec_text, str) or not rec_text.strip():
        return None
    if reason is not None and not isinstance(reason, str):
        return None
    clean_reason = reason.strip() if isinstance(reason, str) and reason.strip() else rec_text.strip()
    return rec_text.strip(), clean_reason
