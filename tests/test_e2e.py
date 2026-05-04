from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import ClimateState, ContextRequest, History, SensorContext

from tests.conftest import make_request


def _llm_payload(
    *,
    action: str,
    comfort_class: str = "comfortable",
    score: float = 0.9,
    confidence: float = 0.9,
    reason: str = "ok",
) -> dict:
    return {
        "id": "x",
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "comfort_score": score,
                            "comfort_class": comfort_class,
                            "confidence": confidence,
                            "recommendation": {"action": action, "reason": reason},
                            "notification_text": None,
                        }
                    ),
                }
            }
        ],
    }


class _MockTransport(httpx.AsyncBaseTransport):
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.calls: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        return httpx.Response(200, json=self.payload)


@pytest.fixture
def patched_client(monkeypatch):
    """
    Подменяет httpx-клиент LLM на мок и вызывает lifespan.
    Возвращает (TestClient, MockTransport).
    """
    transport_holder: dict[str, _MockTransport] = {}

    def factory(payload: dict):
        transport = _MockTransport(payload)
        transport_holder["t"] = transport

        from app.llm import client as client_module

        original_init = client_module.OpenRouterClient.__init__

        def patched_init(self, *args, **kwargs):
            kwargs["http_client"] = httpx.AsyncClient(
                transport=transport, timeout=5.0
            )
            original_init(self, *args, **kwargs)

        monkeypatch.setattr(client_module.OpenRouterClient, "__init__", patched_init)
        return TestClient(app), transport

    return factory


def _post(client: TestClient, req: ContextRequest):
    return client.post("/predict", json=json.loads(req.model_dump_json()))


def test_e2e_cold_returns_heater(patched_client):
    payload = _llm_payload(
        action="turn_heater_on",
        comfort_class="cold",
        score=0.2,
        confidence=0.88,
        reason="холодно",
    )
    client, _ = patched_client(payload)
    with client:
        req = make_request(
            context=SensorContext(
                temperature_c=17.5, humidity_pct=40, occupancy=True
            ),
            history=History(temperature_10m_ago_c=17.8, manual_actions_last_24h=0),
        )
        r = _post(client, req)
    assert r.status_code == 200
    data = r.json()
    assert data["recommendation"]["action"] == "turn_heater_on"
    assert data["comfort_class"] == "cold"


def test_e2e_hot_returns_fan(patched_client):
    payload = _llm_payload(
        action="turn_fan_on",
        comfort_class="hot",
        score=0.15,
        confidence=0.85,
        reason="жарко",
    )
    client, _ = patched_client(payload)
    with client:
        req = make_request(
            context=SensorContext(
                temperature_c=28.0, humidity_pct=55, occupancy=True
            )
        )
        r = _post(client, req)
    assert r.status_code == 200
    assert r.json()["recommendation"]["action"] == "turn_fan_on"


def test_e2e_comfortable_returns_no_action(patched_client):
    payload = _llm_payload(
        action="no_action",
        comfort_class="comfortable",
        score=0.95,
        confidence=0.95,
        reason="всё хорошо",
    )
    client, _ = patched_client(payload)
    with client:
        r = _post(client, make_request())
    assert r.status_code == 200
    body = r.json()
    assert body["recommendation"]["action"] == "no_action"
    assert body["comfort_class"] == "comfortable"


def test_e2e_window_open_overrides_heater(patched_client):
    payload = _llm_payload(
        action="turn_heater_on",
        comfort_class="cold",
        score=0.2,
        confidence=0.9,
        reason="холодно",
    )
    client, _ = patched_client(payload)
    with client:
        req = make_request(
            context=SensorContext(
                temperature_c=17.0,
                humidity_pct=38,
                occupancy=True,
                window_open=True,
            )
        )
        r = _post(client, req)
    assert r.status_code == 200
    body = r.json()
    assert body["recommendation"]["action"] == "no_action"
    assert "window_open_blocks_climate" in body["recommendation"]["reason"]


def test_e2e_recent_manual_action_overrides(patched_client):
    payload = _llm_payload(
        action="turn_heater_off",
        comfort_class="warm",
        score=0.7,
        confidence=0.9,
        reason="достаточно тепло",
    )
    client, _ = patched_client(payload)
    with client:
        req = make_request(
            climate_state=ClimateState(heater_on=True, fan_on=False, light_on=True),
            history=History(
                manual_actions_last_24h=1, last_manual_action_minutes_ago=3
            ),
        )
        r = _post(client, req)
    assert r.status_code == 200
    body = r.json()
    assert body["recommendation"]["action"] == "no_action"
    assert "manual_override_cooldown" in body["recommendation"]["reason"]


def test_health_endpoint():
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
