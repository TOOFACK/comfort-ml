from __future__ import annotations

from dataclasses import dataclass

from app.schemas import ContextRequest
from app.schemas.output import ComfortDecision, Recommendation


@dataclass(frozen=True)
class LocalModelMetadata:
    name: str
    version: str
    status: str
    trained_on: str


LOCAL_MODEL_METADATA = LocalModelMetadata(
    name="ComfortNet-Lite",
    version="0.1.0-draft",
    status="prototype",
    trained_on="decision-log-derived dataset (planned)",
)


class LocalComfortModel:
    """
    Черновой интерфейс под будущую локальную модель.

    Сейчас модуль нужен как точка интеграции и контракт для дальнейшего
    перехода с внешнего LLM API на собственный inference path.
    """

    def predict(self, request: ContextRequest) -> ComfortDecision:
        return ComfortDecision(
            comfort_score=0.5,
            comfort_class="comfortable",
            confidence=0.0,
            recommendation=Recommendation(
                action="no_action",
                reason="Local model prototype is not trained yet.",
            ),
            notification_text=None,
        )
