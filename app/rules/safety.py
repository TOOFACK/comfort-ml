"""Rule-engine поверх LLM-ответа.

Каждое правило, если срабатывает, заменяет recommendation на no_action
и приписывает к reason пометку с original_action и причиной.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import settings
from app.schemas import ContextRequest
from app.schemas.output import ActionType, ComfortDecision, Recommendation

CLIMATE_ACTIONS: frozenset[str] = frozenset(
    {
        "turn_heater_on",
        "turn_heater_off",
        "turn_fan_on",
        "turn_fan_off",
    }
)


@dataclass(frozen=True)
class RuleHit:
    rule: str
    original_action: ActionType
    reason: str


def _is_action_redundant(action: ActionType, req: ContextRequest) -> bool:
    cs = req.climate_state
    redundant = {
        "turn_light_on": cs.light_on,
        "turn_light_off": not cs.light_on,
        "turn_heater_on": cs.heater_on,
        "turn_heater_off": not cs.heater_on,
        "turn_fan_on": cs.fan_on,
        "turn_fan_off": not cs.fan_on,
        "set_curtains_closed": cs.curtains_closed,
        "set_curtains_open": not cs.curtains_closed,
    }
    return redundant.get(action, False)


def apply_safety_rules(
    decision: ComfortDecision, req: ContextRequest
) -> tuple[ComfortDecision, list[RuleHit]]:
    """
    Применяет правила к решению LLM. Возвращает (final_decision, hits).
    Не мутирует исходный объект.
    """
    hits: list[RuleHit] = []
    action = decision.recommendation.action

    if action != "no_action":
        if (
            req.context.window_open
            and action in CLIMATE_ACTIONS
        ):
            hits.append(
                RuleHit(
                    rule="window_open_blocks_climate",
                    original_action=action,
                    reason="Окно открыто — управление климатом отключено.",
                )
            )

        cooldown = settings.manual_override_cooldown_minutes
        last_manual = req.history.last_manual_action_minutes_ago
        if last_manual is not None and last_manual < cooldown:
            hits.append(
                RuleHit(
                    rule="manual_override_cooldown",
                    original_action=action,
                    reason=(
                        f"Ручное действие пользователя {last_manual} мин назад, "
                        f"cooldown {cooldown} мин."
                    ),
                )
            )

        if decision.confidence < settings.min_confidence_threshold:
            hits.append(
                RuleHit(
                    rule="low_confidence",
                    original_action=action,
                    reason=(
                        f"Уверенность {decision.confidence:.2f} ниже порога "
                        f"{settings.min_confidence_threshold:.2f}."
                    ),
                )
            )

        if _is_action_redundant(action, req):
            hits.append(
                RuleHit(
                    rule="redundant_action",
                    original_action=action,
                    reason="Действие уже выполнено в текущем состоянии.",
                )
            )

    if not hits:
        return decision, hits

    primary = hits[0]
    new_reason = f"[{primary.rule}] {primary.reason} (был предложен {primary.original_action})"
    final = decision.model_copy(
        update={
            "recommendation": Recommendation(
                action="no_action",
                reason=new_reason[:200],
            ),
        }
    )
    return final, hits
