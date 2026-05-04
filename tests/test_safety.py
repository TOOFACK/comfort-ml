from __future__ import annotations

from app.rules.safety import apply_safety_rules
from app.schemas import ClimateState, SensorContext, History
from app.schemas.output import ComfortDecision, Recommendation


def _decision(
    action="turn_heater_on", confidence=0.9, comfort_class="cold"
) -> ComfortDecision:
    return ComfortDecision(
        comfort_score=0.3,
        comfort_class=comfort_class,
        confidence=confidence,
        recommendation=Recommendation(action=action, reason="test"),
    )


def test_no_rule_hit_passes_through(request_factory):
    req = request_factory()
    decision = _decision(action="no_action", confidence=0.95, comfort_class="comfortable")
    final, hits = apply_safety_rules(decision, req)
    assert final == decision
    assert hits == []


def test_window_open_blocks_climate_action(request_factory):
    req = request_factory(
        context=SensorContext(
            temperature_c=17.0, humidity_pct=40, occupancy=True, window_open=True
        )
    )
    final, hits = apply_safety_rules(_decision(action="turn_heater_on"), req)
    assert final.recommendation.action == "no_action"
    assert any(h.rule == "window_open_blocks_climate" for h in hits)
    assert hits[0].original_action == "turn_heater_on"


def test_window_open_does_not_block_light(request_factory):
    req = request_factory(
        context=SensorContext(
            temperature_c=22.0, humidity_pct=45, occupancy=True, window_open=True
        ),
        climate_state=ClimateState(heater_on=False, fan_on=False, light_on=False),
    )
    final, hits = apply_safety_rules(
        _decision(action="turn_light_on", comfort_class="comfortable", confidence=0.9),
        req,
    )
    assert final.recommendation.action == "turn_light_on"
    assert hits == []


def test_manual_override_cooldown(request_factory):
    req = request_factory(
        history=History(manual_actions_last_24h=1, last_manual_action_minutes_ago=5),
    )
    final, hits = apply_safety_rules(_decision(action="turn_heater_on"), req)
    assert final.recommendation.action == "no_action"
    assert hits[0].rule == "manual_override_cooldown"


def test_manual_override_after_cooldown_passes(request_factory):
    req = request_factory(
        history=History(manual_actions_last_24h=1, last_manual_action_minutes_ago=60),
    )
    final, hits = apply_safety_rules(_decision(action="turn_heater_on"), req)
    assert final.recommendation.action == "turn_heater_on"
    assert hits == []


def test_low_confidence_triggers_no_action(request_factory):
    req = request_factory()
    final, hits = apply_safety_rules(
        _decision(action="turn_heater_on", confidence=0.4), req
    )
    assert final.recommendation.action == "no_action"
    assert hits[0].rule == "low_confidence"


def test_redundant_action_when_state_already_matches(request_factory):
    req = request_factory(
        climate_state=ClimateState(heater_on=True, fan_on=False, light_on=True),
    )
    final, hits = apply_safety_rules(_decision(action="turn_heater_on"), req)
    assert final.recommendation.action == "no_action"
    assert any(h.rule == "redundant_action" for h in hits)


def test_redundant_action_light_off_when_already_off(request_factory):
    req = request_factory(
        climate_state=ClimateState(heater_on=False, fan_on=False, light_on=False),
    )
    final, hits = apply_safety_rules(
        _decision(action="turn_light_off", comfort_class="comfortable"), req
    )
    assert final.recommendation.action == "no_action"
    assert hits[0].rule == "redundant_action"


def test_multiple_hits_recorded_first_used_in_reason(request_factory):
    req = request_factory(
        context=SensorContext(
            temperature_c=17.0, humidity_pct=40, occupancy=True, window_open=True
        ),
        history=History(manual_actions_last_24h=1, last_manual_action_minutes_ago=2),
    )
    final, hits = apply_safety_rules(
        _decision(action="turn_heater_on", confidence=0.3), req
    )
    rule_names = {h.rule for h in hits}
    assert "window_open_blocks_climate" in rule_names
    assert "manual_override_cooldown" in rule_names
    assert "low_confidence" in rule_names
    assert final.recommendation.action == "no_action"
    assert "[window_open_blocks_climate]" in final.recommendation.reason
