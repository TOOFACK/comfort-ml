# comfort-ml

Сервис рекомендаций комфорта для системы умного дома (`diplom_mirea_vps`).
По контексту комнаты возвращает рекомендуемое действие. Внутри — вызов LLM
через OpenRouter + детерминированный rule-engine поверх ответа модели.

Место в архитектуре:

```
context-service → comfort-ml → scenario-service → edge-bridge → Pi
```

## Стек

- Python 3.11+, FastAPI, Pydantic v2, httpx, structlog
- LLM: OpenRouter, модель по умолчанию `google/gemini-2.5-flash`
  (~$0.0007 за запрос, latency ~1–3 s)
- Деплой: отдельный контейнер на VPS

## Структура

```
comfort-ml/
├── app/
│   ├── main.py              # FastAPI, /predict, /health
│   ├── config.py            # настройки (env vars)
│   ├── schemas/
│   │   ├── input.py         # ContextRequest
│   │   └── output.py        # ComfortDecision
│   ├── llm/
│   │   ├── client.py        # OpenRouter (httpx + retry)
│   │   ├── prompt.py        # SYSTEM_PROMPT + few-shot
│   │   └── parser.py        # JSON → ComfortDecision (+ retry)
│   ├── rules/
│   │   └── safety.py        # rule-engine поверх LLM
│   └── logging/
│       └── decision_log.py  # JSONL пар (вход → выход)
├── tests/
├── Dockerfile
└── pyproject.toml
```

## Конфиг (env)

| Переменная | Дефолт | Назначение |
|---|---|---|
| `OPENROUTER_API_KEY` | — | API-ключ OpenRouter (обязательно) |
| `OPENROUTER_MODEL` | `google/gemini-2.5-flash` | модель |
| `LLM_TIMEOUT_SECONDS` | `15` | таймаут запроса |
| `LLM_TEMPERATURE` | `0.2` | температура |
| `LLM_MAX_RETRIES` | `2` | сетевые ретраи + exponential backoff |
| `MIN_CONFIDENCE_THRESHOLD` | `0.6` | ниже — гасим действие |
| `MANUAL_OVERRIDE_COOLDOWN_MINUTES` | `15` | cooldown после ручного действия |
| `DECISION_LOG_PATH` | `./logs/decisions.jsonl` | путь к JSONL-логу |
| `DECISION_LOG_ENABLED` | `true` | включён ли лог |

См. `.env.example`.

## Локальный запуск

```bash
# через uv
uv venv -p 3.11
uv pip install -e ".[dev]"
export OPENROUTER_API_KEY=sk-or-v1-...
.venv/bin/uvicorn app.main:app --reload
```

## Тесты

```bash
.venv/bin/pytest -q
```

Покрыто: схемы, snapshot-сборка промпта, все 4 правила safety,
e2e через мок OpenRouter (5 кейсов: cold / hot / comfort / window_open /
recent manual action).

## Docker

```bash
docker build -t comfort-ml .
docker run --rm -p 8000:8000 \
  -e OPENROUTER_API_KEY=sk-or-v1-... \
  -v $(pwd)/logs:/app/logs \
  comfort-ml
```

## API

### `GET /health`

```json
{"status": "ok"}
```

### `POST /predict`

```bash
curl -s http://localhost:8000/predict \
  -H 'Content-Type: application/json' \
  -d '{
    "edge_id": "edge-1",
    "room_id": "living",
    "user_id": "u-1",
    "timestamp": "2026-05-04T12:00:00Z",
    "context": {
      "temperature_c": 17.5,
      "humidity_pct": 40,
      "occupancy": true,
      "window_open": false,
      "door_open": false,
      "co2_ppm": 600,
      "illuminance_lux": 200
    },
    "climate_state": {
      "heater_on": false,
      "fan_on": false,
      "humidifier_on": false,
      "ac_on": false,
      "light_on": true,
      "curtains_closed": false
    },
    "history": {
      "temperature_10m_ago_c": 17.8,
      "temperature_30m_ago_c": 18.4,
      "humidity_30m_ago_pct": 41,
      "manual_actions_last_24h": 0,
      "last_manual_action_minutes_ago": null
    },
    "profile": {
      "preferred_temperature_c": 22.0,
      "preferred_humidity_pct": 45.0,
      "temperature_tolerance_c": 1.5,
      "humidity_tolerance_pct": 10.0
    },
    "feedback": null
  }' | jq
```

Ответ:

```json
{
  "comfort_score": 0.2,
  "comfort_class": "cold",
  "confidence": 0.88,
  "recommendation": {
    "action": "turn_heater_on",
    "reason": "Температура 17.5°C ниже целевой 22°C, окно закрыто."
  },
  "notification_text": "В комнате прохладно, включаю обогреватель."
}
```

## Pipeline решения

1. `build_messages(req)` — system prompt + 3 few-shot + текущий запрос.
2. `OpenRouterClient.chat` — вызов с `response_format=json_object`,
   `temperature=0.2`, до 2 ретраев на 5xx/timeout/429 с экспоненциальным
   backoff.
3. `call_and_parse` — `json.loads` + `ComfortDecision(**raw)`.
   На `ValidationError` — один диалоговый ретрай (модель видит свою
   прошлую попытку и текст ошибки). Дважды упало — fallback на
   `no_action` + `confidence=0.0`.
4. `apply_safety_rules` — 4 правила:
   - `window_open_blocks_climate` — не трогаем климат при открытом окне
   - `manual_override_cooldown` — `last_manual_action < 15 min` → no_action
   - `low_confidence` — `confidence < 0.6` → no_action
   - `redundant_action` — действие совпадает с текущим состоянием
5. `DecisionLogger` — JSONL: вход + сырой ответ LLM + финальное решение
   + сработавшие правила + latency. Это будущий датасет для замены LLM
   на свою модель.

## Стоимость

Промпт ≈ **1300 input + 150 output токенов** (system + 6 few-shot + JSON).
Замер на 5 реальных запросах: **$0.0036 / 5 = ~$0.0007 за запрос** на
`google/gemini-2.5-flash`. Дешёвые альтернативы (если важна цена):

| Модель | $ / запрос |
|---|---|
| `google/gemini-2.5-flash-lite` | ~$0.00019 |
| `meta-llama/llama-3.3-70b-instruct` | ~$0.00018 |
| `openai/gpt-4o-mini` | ~$0.00028 |
| `google/gemini-2.5-flash` ← дефолт | ~$0.00076 |
| `anthropic/claude-haiku-4.5` | ~$0.0021 |

> **Важно:** все `:free`-варианты на OpenRouter (`gemma:free`, `qwen:free`,
> `llama:free` …) часто возвращают `429` "rate-limited upstream" даже на
> платном аккаунте. Для прода держим платный flash.

## Логи решений

Каждый вызов `/predict` дописывает в `DECISION_LOG_PATH` строку:

```json
{
  "timestamp": "2026-05-04T12:00:01.234Z",
  "room_id": "living",
  "user_id": "u-1",
  "edge_id": "edge-1",
  "input": { "...": "ContextRequest" },
  "llm_raw_output": "{\"comfort_score\": 0.2, ...}",
  "final_decision": { "...": "ComfortDecision после rule-engine" },
  "rule_hits": [
    {"rule": "window_open_blocks_climate", "original_action": "turn_heater_on", "reason": "..."}
  ],
  "latency_ms": 612.4
}
```
