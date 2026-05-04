from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import ContextRequest
from app.schemas.output import ComfortDecision, Recommendation


def test_context_request_minimal_valid(request_factory):
    req = request_factory()
    assert req.room_id == "living"
    assert req.profile.preferred_temperature_c == 22.0


def test_context_request_rejects_humidity_out_of_range(request_factory):
    with pytest.raises(ValidationError):
        request_factory(
            context={
                "temperature_c": 22.0,
                "humidity_pct": 150,
                "occupancy": True,
            }
        )


def test_comfort_decision_score_bounds():
    with pytest.raises(ValidationError):
        ComfortDecision(
            comfort_score=1.5,
            comfort_class="comfortable",
            confidence=0.9,
            recommendation=Recommendation(action="no_action", reason="ok"),
        )


def test_comfort_decision_action_enum():
    with pytest.raises(ValidationError):
        ComfortDecision(
            comfort_score=0.5,
            comfort_class="comfortable",
            confidence=0.9,
            recommendation=Recommendation(action="explode", reason="boom"),  # type: ignore[arg-type]
        )


def test_comfort_decision_reason_too_long():
    with pytest.raises(ValidationError):
        ComfortDecision(
            comfort_score=0.5,
            comfort_class="comfortable",
            confidence=0.9,
            recommendation=Recommendation(action="no_action", reason="x" * 300),
        )


def test_comfort_decision_class_enum():
    with pytest.raises(ValidationError):
        ComfortDecision(
            comfort_score=0.5,
            comfort_class="freezing",  # type: ignore[arg-type]
            confidence=0.9,
            recommendation=Recommendation(action="no_action", reason="ok"),
        )


def test_comfort_decision_round_trip():
    d = ComfortDecision(
        comfort_score=0.9,
        comfort_class="comfortable",
        confidence=0.92,
        recommendation=Recommendation(action="no_action", reason="ok"),
        notification_text=None,
    )
    payload = d.model_dump_json()
    restored = ComfortDecision.model_validate_json(payload)
    assert restored == d
