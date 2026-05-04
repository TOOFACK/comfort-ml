from typing import Literal, get_args

from pydantic import BaseModel, Field

ActionType = Literal[
    "turn_light_on",
    "turn_light_off",
    "turn_heater_on",
    "turn_heater_off",
    "turn_fan_on",
    "turn_fan_off",
    "set_curtains_open",
    "set_curtains_closed",
    "no_action",
]

ComfortClass = Literal[
    "cold", "cool", "comfortable", "warm", "hot", "humid", "dry"
]

ACTION_VALUES: tuple[str, ...] = get_args(ActionType)
COMFORT_CLASS_VALUES: tuple[str, ...] = get_args(ComfortClass)


class Recommendation(BaseModel):
    action: ActionType
    reason: str = Field(max_length=200)


class ComfortDecision(BaseModel):
    comfort_score: float = Field(ge=0, le=1)
    comfort_class: ComfortClass
    confidence: float = Field(ge=0, le=1)
    recommendation: Recommendation
    notification_text: str | None = Field(default=None, max_length=300)
