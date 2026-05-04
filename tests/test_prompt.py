from __future__ import annotations

import json

from app.llm.prompt import (
    FEW_SHOT_EXAMPLES,
    SYSTEM_PROMPT,
    build_messages,
)
from app.schemas.output import ACTION_VALUES, COMFORT_CLASS_VALUES


def test_system_prompt_lists_all_actions():
    for action in ACTION_VALUES:
        assert action in SYSTEM_PROMPT


def test_system_prompt_lists_all_comfort_classes():
    for c in COMFORT_CLASS_VALUES:
        assert c in SYSTEM_PROMPT


def test_few_shots_alternate_user_assistant():
    assert len(FEW_SHOT_EXAMPLES) == 6
    expected = ["user", "assistant"] * 3
    assert [m["role"] for m in FEW_SHOT_EXAMPLES] == expected


def test_few_shots_assistant_payloads_valid_json():
    for msg in FEW_SHOT_EXAMPLES:
        if msg["role"] == "assistant":
            data = json.loads(msg["content"])
            assert "comfort_score" in data
            assert "recommendation" in data
            assert data["recommendation"]["action"] in ACTION_VALUES


def test_build_messages_structure(request_factory):
    req = request_factory()
    messages = build_messages(req)
    assert messages[0]["role"] == "system"
    assert messages[0]["content"] == SYSTEM_PROMPT
    assert messages[1:7] == FEW_SHOT_EXAMPLES
    assert messages[-1]["role"] == "user"
    payload = json.loads(messages[-1]["content"])
    assert payload["room_id"] == "living"
    assert payload["context"]["temperature_c"] == 22.0


def test_build_messages_is_deterministic(request_factory):
    req = request_factory()
    a = build_messages(req)
    b = build_messages(req)
    assert a == b
