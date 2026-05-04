"""Сборка system + user-сообщений для LLM."""

from __future__ import annotations

import json

from app.schemas import ContextRequest
from app.schemas.output import ACTION_VALUES, COMFORT_CLASS_VALUES

SYSTEM_PROMPT = f"""Ты — модуль оценки комфорта в системе умного дома.
Твоя задача — по текущему контексту комнаты предложить ОДНО рекомендуемое действие.

Принципы:
1. Консервативность. Если нет уверенности — возвращай "no_action".
2. Уважай ручные действия пользователя. Если он недавно что-то переключал —
   не отменяй это решение.
3. Безопасность важнее эффективности. Не включай обогрев/охлаждение
   при открытом окне или двери.
4. Ориентируйся на профиль пользователя (preferred_temperature_c,
   preferred_humidity_pct, tolerance) — он определяет понятие "комфорт".
5. Учитывай тренд (история температуры/влажности): если уже движется
   в сторону комфорта — лучше не вмешиваться.
6. Не предлагай действие, которое уже выполнено (если heater_on=true,
   не возвращай turn_heater_on).

Допустимые действия (поле recommendation.action):
{json.dumps(list(ACTION_VALUES), ensure_ascii=False)}

Допустимые классы комфорта (поле comfort_class):
{json.dumps(list(COMFORT_CLASS_VALUES), ensure_ascii=False)}

Формат ответа: верни ТОЛЬКО валидный JSON-объект, без пояснений и markdown.
Структура:
{{
  "comfort_score": float в [0, 1],
  "comfort_class": один из перечисленных классов,
  "confidence": float в [0, 1],
  "recommendation": {{
    "action": одно из перечисленных действий,
    "reason": строка до 200 символов на русском
  }},
  "notification_text": строка до 300 символов или null
}}
"""

FEW_SHOT_EXAMPLES: list[dict[str, str]] = [
    {
        "role": "user",
        "content": json.dumps(
            {
                "context": {
                    "temperature_c": 17.5,
                    "humidity_pct": 40,
                    "occupancy": True,
                    "window_open": False,
                    "door_open": False,
                },
                "climate_state": {
                    "heater_on": False,
                    "fan_on": False,
                    "light_on": True,
                },
                "history": {
                    "temperature_10m_ago_c": 17.8,
                    "temperature_30m_ago_c": 18.4,
                    "manual_actions_last_24h": 0,
                    "last_manual_action_minutes_ago": None,
                },
                "profile": {
                    "preferred_temperature_c": 22.0,
                    "preferred_humidity_pct": 45.0,
                    "temperature_tolerance_c": 1.5,
                    "humidity_tolerance_pct": 10.0,
                },
            },
            ensure_ascii=False,
        ),
    },
    {
        "role": "assistant",
        "content": json.dumps(
            {
                "comfort_score": 0.2,
                "comfort_class": "cold",
                "confidence": 0.88,
                "recommendation": {
                    "action": "turn_heater_on",
                    "reason": "Температура 17.5°C на 4.5°C ниже целевой 22°C и продолжает падать; окно закрыто.",
                },
                "notification_text": "В комнате прохладно, включаю обогреватель.",
            },
            ensure_ascii=False,
        ),
    },
    {
        "role": "user",
        "content": json.dumps(
            {
                "context": {
                    "temperature_c": 17.0,
                    "humidity_pct": 38,
                    "occupancy": True,
                    "window_open": True,
                    "door_open": False,
                },
                "climate_state": {
                    "heater_on": False,
                    "fan_on": False,
                    "light_on": True,
                },
                "history": {
                    "manual_actions_last_24h": 0,
                    "last_manual_action_minutes_ago": None,
                },
                "profile": {
                    "preferred_temperature_c": 22.0,
                    "preferred_humidity_pct": 45.0,
                    "temperature_tolerance_c": 1.5,
                    "humidity_tolerance_pct": 10.0,
                },
            },
            ensure_ascii=False,
        ),
    },
    {
        "role": "assistant",
        "content": json.dumps(
            {
                "comfort_score": 0.25,
                "comfort_class": "cold",
                "confidence": 0.7,
                "recommendation": {
                    "action": "no_action",
                    "reason": "Окно открыто — включать обогрев небезопасно и неэффективно.",
                },
                "notification_text": "Холодно, но окно открыто — закройте окно, чтобы я мог включить обогрев.",
            },
            ensure_ascii=False,
        ),
    },
    {
        "role": "user",
        "content": json.dumps(
            {
                "context": {
                    "temperature_c": 22.1,
                    "humidity_pct": 46,
                    "occupancy": True,
                    "window_open": False,
                    "door_open": False,
                },
                "climate_state": {
                    "heater_on": False,
                    "fan_on": False,
                    "light_on": True,
                },
                "history": {
                    "temperature_10m_ago_c": 22.0,
                    "manual_actions_last_24h": 1,
                    "last_manual_action_minutes_ago": 60,
                },
                "profile": {
                    "preferred_temperature_c": 22.0,
                    "preferred_humidity_pct": 45.0,
                    "temperature_tolerance_c": 1.5,
                    "humidity_tolerance_pct": 10.0,
                },
            },
            ensure_ascii=False,
        ),
    },
    {
        "role": "assistant",
        "content": json.dumps(
            {
                "comfort_score": 0.92,
                "comfort_class": "comfortable",
                "confidence": 0.95,
                "recommendation": {
                    "action": "no_action",
                    "reason": "Параметры в пределах целевого профиля, тренд стабилен.",
                },
                "notification_text": None,
            },
            ensure_ascii=False,
        ),
    },
]


def _serialize_request(req: ContextRequest) -> str:
    """Сериализуем запрос в стабильный JSON для воспроизводимости промпта."""
    return req.model_dump_json(exclude_none=False, indent=None)


def build_messages(req: ContextRequest) -> list[dict[str, str]]:
    """Собирает сообщения для chat.completions: system + few-shot + текущий запрос."""
    messages: list[dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]
    messages.extend(FEW_SHOT_EXAMPLES)
    messages.append(
        {
            "role": "user",
            "content": _serialize_request(req),
        }
    )
    return messages
