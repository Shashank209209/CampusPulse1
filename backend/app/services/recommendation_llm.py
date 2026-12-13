"""DeepSeek advisory & VTU contribution review clients with strict grounding and template fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from collections import OrderedDict
from typing import Any

import httpx


_ADVISOR_SYSTEM_PROMPT = (
    "You are CampusPulse's energy operations advisor. Rewrite already-calculated building metrics "
    "into concise, practical facility-manager advice. Strict rules:\n"
    "1. Cite ONLY numbers present in the input JSON. Never invent, extrapolate, or alter kWh, INR, CO2, or percentages.\n"
    "2. Never invent unverified physical causes or claim physical hardware actuation — outputs are schedule recommendations only.\n"
    "3. Respect class schedules, essential loads, and comfort bounds; state that all values are simulated estimates.\n"
    "4. Respond with valid JSON containing two string keys: "
    '"recommendation_text" (1-2 actionable sentences) and "reason" (1-2 evidence-based sentences).'
)

_REVIEW_SYSTEM_PROMPT = (
    "You are CampusPulse's sustainability reviewer for VTU 100-Activity-Point student contributions. "
    "Evaluate whether a student's blog + attachment evidence describes a genuine, concrete electricity-saving or sustainability action on campus.\n"
    "Strict rules:\n"
    "1. Approve only genuine, detailed campus electricity-saving actions (e.g., turning off idle ACs/lights/PCs, daylight use, energy audits, student awareness drives).\n"
    "2. Reject spam, vague one-liners, or physically implausible claims with approved=false and suggested_points=0, explaining what evidence is needed.\n"
    "3. Award suggested_points between 2 and 10 when approved (higher when concrete actions, verified room details, and attachments are included).\n"
    "4. Never claim official university credit authority — approved posts join the College Recommendation List pending faculty coordinator sign-off.\n"
    "5. Respond strictly with valid JSON keys: "
    '"approved" (boolean), "suggested_points" (integer 0-10), "impact_summary" (1 concise sentence), '
    '"review_feedback" (1-2 constructive sentences), "recommendation_reason" (1 sentence for college coordinator queue).'
)


class _BaseDeepSeekJSONClient:
    """Shared async DeepSeek JSON client with bounded LRU cache and sanitized logging."""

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
        self._cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._cache_lock = threading.Lock()
        self._cache_limit = max(1, cache_limit)
        self._logger = logging.getLogger(__name__)

    @property
    def enabled(self) -> bool:
        return self.api_key is not None

    async def _post_json(
        self,
        system_prompt: str,
        facts: dict[str, Any],
        *,
        max_tokens: int = 240,
        temperature: float = 0.2,
    ) -> dict[str, Any] | None:
        if not self.enabled:
            return None

        serialized = json.dumps(facts, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        cache_key = hashlib.sha256(f"{self.model}|{system_prompt[:48]}|{serialized}".encode("utf-8")).hexdigest()
        with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached is not None:
                self._cache.move_to_end(cache_key)
                return dict(cached)

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": serialized},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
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
                self._logger.warning("deepseek_http_error status=%s", response.status_code)
                return None

            body = response.json()
            content = body.get("choices", [{}])[0].get("message", {}).get("content", "")
            parsed = _parse_json_object(content)
            if parsed is None:
                self._logger.warning("deepseek_parse_failed")
                return None

            with self._cache_lock:
                self._cache[cache_key] = dict(parsed)
                self._cache.move_to_end(cache_key)
                while len(self._cache) > self._cache_limit:
                    self._cache.popitem(last=False)
            return parsed
        except Exception as exc:
            self._logger.warning("deepseek_unavailable reason=%s", type(exc).__name__)
            return None


class DeepSeekRecommendationAdvisor(_BaseDeepSeekJSONClient):
    """Phrases pre-computed schedule optimization and forecast metrics via DeepSeek."""

    async def advise(self, facts: dict[str, Any]) -> tuple[str, str] | None:
        obj = await self._post_json(_ADVISOR_SYSTEM_PROMPT, facts, max_tokens=220)
        if obj is None:
            return None
        rec_text = obj.get("recommendation_text")
        reason = obj.get("reason")
        if not isinstance(rec_text, str) or not rec_text.strip():
            return None
        if reason is not None and not isinstance(reason, str):
            return None
        clean_reason = reason.strip() if isinstance(reason, str) and reason.strip() else rec_text.strip()
        return rec_text.strip(), clean_reason


class DeepSeekContributionReviewer(_BaseDeepSeekJSONClient):
    """Instantly reviews student sustainability blogs and attachment evidence for VTU activity points."""

    async def review(self, facts: dict[str, Any]) -> dict[str, Any]:
        obj = await self._post_json(_REVIEW_SYSTEM_PROMPT, facts, max_tokens=280)
        if obj is not None and isinstance(obj.get("approved"), bool):
            approved = bool(obj["approved"])
            raw_pts = obj.get("suggested_points", 0)
            try:
                pts = int(raw_pts)
            except (TypeError, ValueError):
                pts = 5 if approved else 0
            pts = max(2, min(10, pts)) if approved else 0
            impact = str(obj.get("impact_summary") or "").strip() or "Verified student sustainability contribution."
            feedback = str(obj.get("review_feedback") or "").strip() or (
                "Approved by DeepSeek AI and added to the College Recommendation List."
                if approved
                else "Please expand your electricity-saving steps and attach clear proof."
            )
            reason = str(obj.get("recommendation_reason") or "").strip() or impact
            return {
                "approved": approved,
                "suggested_points": pts,
                "impact_summary": impact,
                "review_feedback": feedback,
                "recommendation_reason": reason,
                "ai_reviewer": self.model,
            }
        return _heuristic_review_fallback(facts)


def _heuristic_review_fallback(facts: dict[str, Any]) -> dict[str, Any]:
    text = f"{facts.get('title', '')} {facts.get('blog_text', '')}".lower()
    words = [word for word in text.split() if len(word) > 1]
    keywords = {
        "ac", "air", "light", "lights", "fan", "fans", "computer", "computers", "pc", "lab",
        "projector", "switch", "shut", "shutdown", "off", "idle", "energy", "electricity",
        "power", "kwh", "solar", "daylight", "sustainable", "save", "saved", "saving",
        "awareness", "audit", "ventilation", "unplugged", "conservation",
    }
    hits = sum(1 for word in words if word.strip(".,!?:;()[]") in keywords)
    attachments = facts.get("attachments") or []
    has_proof = len(attachments) > 0
    estimated = facts.get("estimated_kwh_saved")
    approved = len(words) >= 12 and hits >= 2
    if not approved:
        return {
            "approved": False,
            "suggested_points": 0,
            "impact_summary": "Insufficient campus electricity-saving detail for VTU activity approval.",
            "review_feedback": (
                "Needs revision: please describe specific equipment/lighting actions taken in at least "
                "12 words and attach supporting photo or log evidence."
            ),
            "recommendation_reason": "Submission requires clearer sustainability evidence before recommendation.",
            "ai_reviewer": "rule_fallback",
        }
    points = 4 + (2 if has_proof else 0) + (2 if len(words) >= 30 else 0) + (1 if estimated else 0)
    points = max(2, min(10, points))
    room_id = facts.get("room_id") or "campus zone"
    method = facts.get("method_category") or "electricity conservation"
    return {
        "approved": True,
        "suggested_points": points,
        "impact_summary": f"Student documented {method} in {room_id} with {len(attachments)} attachment(s).",
        "review_feedback": (
            f"Pre-approved by CampusPulse fallback reviewer for +{points} VTU points "
            f"(pending coordinator verification)."
        ),
        "recommendation_reason": (
            f"Concrete {method} initiative in {room_id}"
            + (f" citing ~{estimated} kWh saved." if estimated else ".")
        ),
        "ai_reviewer": "rule_fallback",
    }


def _parse_json_object(content: Any) -> dict[str, Any] | None:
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
    return obj if isinstance(obj, dict) else None
