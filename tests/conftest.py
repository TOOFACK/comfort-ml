from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest

os.environ.setdefault("OPENROUTER_API_KEY", "test-key")
os.environ.setdefault("DECISION_LOG_ENABLED", "false")

from app.schemas import (  # noqa: E402
    ClimateState,
    ContextRequest,
    Feedback,
    History,
    SensorContext,
    UserProfile,
)


def make_request(**overrides) -> ContextRequest:
    base = dict(
        edge_id="edge-1",
        room_id="living",
        user_id="u-1",
        timestamp=datetime(2026, 5, 4, 12, 0, tzinfo=timezone.utc),
        context=SensorContext(
            temperature_c=22.0,
            humidity_pct=45.0,
            occupancy=True,
            window_open=False,
            door_open=False,
            co2_ppm=600,
            illuminance_lux=400,
        ),
        climate_state=ClimateState(
            heater_on=False,
            fan_on=False,
            humidifier_on=False,
            ac_on=False,
            light_on=True,
            curtains_closed=False,
        ),
        history=History(
            temperature_10m_ago_c=22.0,
            temperature_30m_ago_c=22.0,
            humidity_30m_ago_pct=45.0,
            manual_actions_last_24h=0,
            last_manual_action_minutes_ago=None,
        ),
        profile=UserProfile(),
        feedback=None,
    )
    base.update(overrides)
    return ContextRequest(**base)


@pytest.fixture
def request_factory():
    return make_request
