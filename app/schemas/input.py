from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SensorContext(BaseModel):
    temperature_c: float = Field(ge=-50, le=70)
    humidity_pct: float = Field(ge=0, le=100)
    occupancy: bool
    window_open: bool = False
    door_open: bool = False
    co2_ppm: int | None = Field(default=None, ge=0, le=10000)
    illuminance_lux: int | None = Field(default=None, ge=0, le=200000)


class ClimateState(BaseModel):
    heater_on: bool
    fan_on: bool
    humidifier_on: bool = False
    ac_on: bool = False
    light_on: bool = False
    curtains_closed: bool = False


class History(BaseModel):
    temperature_10m_ago_c: float | None = None
    temperature_30m_ago_c: float | None = None
    humidity_30m_ago_pct: float | None = None
    manual_actions_last_24h: int = Field(default=0, ge=0)
    last_manual_action_minutes_ago: int | None = Field(default=None, ge=0)


class UserProfile(BaseModel):
    preferred_temperature_c: float = 22.0
    preferred_humidity_pct: float = 45.0
    temperature_tolerance_c: float = Field(default=1.5, gt=0)
    humidity_tolerance_pct: float = Field(default=10.0, gt=0)


class Feedback(BaseModel):
    last_feedback: Literal["cold", "hot", "comfortable", "humid", "dry"] | None = None
    last_feedback_minutes_ago: int | None = Field(default=None, ge=0)


class ContextRequest(BaseModel):
    edge_id: str
    room_id: str
    user_id: str
    timestamp: datetime
    context: SensorContext
    climate_state: ClimateState
    history: History
    profile: UserProfile
    feedback: Feedback | None = None
