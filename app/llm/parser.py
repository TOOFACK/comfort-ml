"""Парсинг ответа LLM в ComfortDecision с одним ретраем при ValidationError."""

from __future__ import annotations

import json

import structlog
from pydantic import ValidationError

from app.llm.client import OpenRouterClient, OpenRouterError
from app.schemas.output import ComfortDecision, Recommendation

log = structlog.get_logger(__name__)


def _fallback_decision(reason: str) -> ComfortDecision:
    return ComfortDecision(
        comfort_score=0.5,
        comfort_class="comfortable",
        confidence=0.0,
        recommendation=Recommendation(action="no_action", reason=reason[:200]),
        notification_text=None,
    )


def _parse_raw(raw: str) -> ComfortDecision:
    data = json.loads(raw)
    return ComfortDecision(**data)


async def call_and_parse(
    client: OpenRouterClient, messages: list[dict[str, str]]
) -> tuple[ComfortDecision, str]:
    """
    Возвращает (decision, raw_llm_output).
    При ValidationError делает один ретрай с retry-сообщением.
    При повторной ошибке или сетевой ошибке — fallback no_action c confidence=0.
    """
    try:
        raw = await client.chat(messages)
    except OpenRouterError as e:
        log.error("llm_unreachable", error=str(e))
        return _fallback_decision("LLM недоступна, безопасный fallback."), ""

    try:
        return _parse_raw(raw), raw
    except (json.JSONDecodeError, ValidationError, TypeError) as e:
        log.warning("llm_validation_failed", error=str(e), raw=raw[:500])
        retry_messages = list(messages) + [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": (
                    "Твой предыдущий ответ не прошёл валидацию: "
                    f"{e}. Верни ТОЛЬКО валидный JSON по описанной схеме, "
                    "без markdown и пояснений."
                ),
            },
        ]
        try:
            raw2 = await client.chat(retry_messages)
        except OpenRouterError as e2:
            log.error("llm_retry_unreachable", error=str(e2))
            return _fallback_decision(
                "LLM не ответила корректно, безопасный fallback."
            ), raw

        try:
            return _parse_raw(raw2), raw2
        except (json.JSONDecodeError, ValidationError, TypeError) as e2:
            log.error("llm_validation_failed_twice", error=str(e2), raw=raw2[:500])
            return _fallback_decision(
                "LLM дважды не вернула валидный ответ."
            ), raw2
