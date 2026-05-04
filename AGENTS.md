# AGENTS.md — `comfort-ml`

Инструкции для AI-ассистентов (Claude Code, Codex, Cursor и т.п.),
работающих в этом репозитории. Человеку — см. `README.md`.

## Что это и зачем

Микросервис из системы умного дома (`diplom_mirea_vps`). Принимает контекст
комнаты, возвращает рекомендуемое действие. Внутри — LLM через OpenRouter
+ детерминированный rule-engine поверх ответа.

Место в пайплайне:

```
context-service → comfort-ml → scenario-service → edge-bridge → Pi
```

Это **дипломный проект**. Не оверинженер — рабочий путь важнее красоты.
Нагрузка низкая (десятки запросов/мин на демо-стенде).

## Карта кода

| Что | Где |
|---|---|
| FastAPI, эндпоинты | `app/main.py` |
| Env-настройки | `app/config.py` (Pydantic Settings) |
| Контракт API | `app/schemas/input.py`, `app/schemas/output.py` |
| Сборка промпта | `app/llm/prompt.py` |
| OpenRouter HTTP | `app/llm/client.py` |
| Парсер + retry | `app/llm/parser.py` |
| Rule-engine | `app/rules/safety.py` |
| JSONL-лог решений | `app/logging/decision_log.py` |
| Тесты (pytest) | `tests/` |

## Поток одного `/predict`

1. `build_messages(req)` — system + 6 few-shot + текущий запрос.
2. `OpenRouterClient.chat(...)` — `response_format: json_object`,
   2 ретрая на 5xx/429/timeout с экспоненциальным backoff.
3. `call_and_parse(...)` — `json.loads → ComfortDecision`. На
   `ValidationError` ровно один диалоговый ретрай (модель видит свой
   прошлый ответ и текст ошибки). Дважды упало — fallback `no_action`,
   `confidence=0`.
4. `apply_safety_rules(decision, req)` — четыре правила, см. ниже.
   Возвращает `(final, hits)`, **не мутирует** входной decision.
5. `DecisionLogger.log(...)` — JSONL-строка с входом/raw/final/hits/latency.

## Rule-engine (важно понимать)

Четыре правила в `app/rules/safety.py`:

| Rule | Когда срабатывает | Что делает |
|---|---|---|
| `window_open_blocks_climate` | окно открыто и action — климатический | → `no_action` |
| `manual_override_cooldown` | `last_manual_action_minutes_ago < MANUAL_OVERRIDE_COOLDOWN_MINUTES` | → `no_action` |
| `low_confidence` | `confidence < MIN_CONFIDENCE_THRESHOLD` | → `no_action` |
| `redundant_action` | `action` уже соответствует `climate_state` | → `no_action` |

Каждое срабатывание попадает в `rule_hits` лога с `original_action` и
человекочитаемым `reason`. В финальном `recommendation.reason` пишем
**только первое** правило — но в логе остаются все.

> **Известное ограничение:** при rule hit `notification_text` от LLM
> не обнуляется — может рассинхрониться с финальным `action`.
> Если будем показывать пользователю — обнулять в `apply_safety_rules`.

## Конвенции по коду

- **Pydantic v2** только. `BaseModel`, `model_dump`, `model_validate`,
  `model_copy(update=...)`. Никакого v1-API.
- **Без мутаций** входных моделей в rule-engine. Используем `model_copy`.
- **structlog в JSON.** Все логи — структурированные. Ключи событий —
  `snake_case` (`predict`, `llm_call_failed`, `decision_log_write_failed`).
  Не используем `print`.
- **Async везде.** httpx — `AsyncClient`. Файловая запись лога — через
  `asyncio.to_thread` под `asyncio.Lock`, чтобы не сериализовать запросы.
- **Конфиг — только через `app.config.settings`.** Не читаем `os.environ`
  напрямую в коде (тесты могут падать из-за порядка импортов).
- **Type hints обязательны.** Стиль PEP 604 (`int | None`, не
  `Optional[int]`). Python 3.11+.
- **Зависимости — в `pyproject.toml`.** Не добавляй runtime-зависимости
  в `[project.optional-dependencies].dev`.
- **Без комментариев-капитанов.** Комментарии — только когда без них
  не понять *почему*. Имена переменных и функций важнее.

## Промпт и few-shot

`app/llm/prompt.py`. **`SYSTEM_PROMPT` детерминирован** — собирается
из enum `ActionType`/`ComfortClass` через `get_args(...)`. Если меняешь
enum в `schemas/output.py` — промпт обновится автоматически.

Тест `test_build_messages_is_deterministic` гарантирует, что сборка
сообщений стабильна на одинаковом входе. Не ломай это — иначе
кэширование промпта на стороне OpenRouter перестанет работать.

## Тесты — что и где

| Файл | Что покрывает |
|---|---|
| `test_schemas.py` | границы полей, enum, round-trip JSON |
| `test_prompt.py` | стабильность сборки, валидность few-shot |
| `test_safety.py` | каждое из 4 правил отдельно + комбинации |
| `test_e2e.py` | 5 сценариев через мок OpenRouter (httpx transport) |

`tests/conftest.py` даёт `request_factory` — фикстура для построения
`ContextRequest` с дефолтами. **Добавляешь новое поле в схему — обнови
`make_request`** (иначе все e2e-тесты упадут).

E2E мокает OpenRouter через `httpx.AsyncBaseTransport`, не через
`respx` — потому что httpx-клиент создаётся в lifespan приложения,
а respx требует глобального патча. Транспорт подменяется через
`monkeypatch.setattr(OpenRouterClient.__init__, ...)`.

## Что нельзя ломать

- **Контракт API.** `ContextRequest` и `ComfortDecision` — это договор
  с `context-service` и `scenario-service`. Меняешь — синхронь с Максом
  и обнови schema-тесты.
- **JSONL decision_log.** Это будущий датасет для замены LLM на свою
  модель. Поля `input`, `llm_raw_output`, `final_decision`, `rule_hits`,
  `latency_ms` — стабильные, не переименовывай.
- **Fallback `no_action` с `confidence=0`.** Никогда не предлагать
  действие, если LLM сломалась — это инвариант безопасности.

## Локальный воркфлоу

```bash
# уже создано
.venv/bin/pytest -q                                   # все тесты должны быть зелёные перед коммитом
.venv/bin/uvicorn app.main:app --reload               # локальный сервер, .env подхватывается
```

`OPENROUTER_API_KEY` лежит в локальном `.env` (не коммитим). Для тестов
он не нужен — e2e мокает HTTP, юнит-тесты не ходят в сеть.

## OpenRouter — гочи

- **Все `:free`-модели часто 429-ят апстрим** ("Provider returned error"),
  даже на платном аккаунте. Не предлагай вернуться на `:free` без
  отдельного probe-запроса. Дефолт сейчас — `google/gemini-2.5-flash`.
- `response_format: {"type": "json_object"}` поддерживают **не все**
  модели через OpenRouter. Если меняешь модель — проверь, что
  `json.loads(content)` парсится. Llama 3.x иногда оборачивает JSON
  в markdown — тогда нужен парсер с очисткой ` ```json `.
- `temperature=0.2` оставляем — на 0.0 модель залипает на повторах
  one-shot примеров.

## Что делать НЕ надо

- Не добавлять SQLite/Postgres для логов — JSONL достаточно для дипломки
  и проще читается глазами при разборе.
- Не делать абстракции вида `BaseLLMProvider` под "вдруг сменим OpenRouter".
  Сменим — отрефакторим, сейчас один провайдер.
- Не подключать `tenacity` ради ретраев — текущий цикл с backoff в
  `client.py` достаточный.
- Не переписывать промпт в Markdown/XML без замера качества на 5
  сценариях из e2e (cold/hot/comfort/window_open/manual). Текущий
  JSON-стиль few-shot прошёл проверку на gemini-2.5-flash.

## Если что-то падает

| Симптом | Куда смотреть |
|---|---|
| `503 OPENROUTER_API_KEY is not configured` | `.env` или env при запуске |
| Ответ всегда fallback `no_action confidence=0` | `app/llm/client.py` лог `llm_call_failed` — обычно 429 на free-моделях |
| `ValidationError` на парсе ответа | модель не поддерживает `json_object` — поменять `OPENROUTER_MODEL` |
| Все e2e-тесты упали после правок схемы | обнови `tests/conftest.py:make_request` |
| `decision_log_write_failed` | проверь права на `DECISION_LOG_PATH`, в Docker — volume |
