"""JSONL-лог пар (вход → выход) для будущего датасета."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import structlog

from app.config import settings
from app.rules.safety import RuleHit
from app.schemas import ContextRequest
from app.schemas.output import ComfortDecision

log = structlog.get_logger(__name__)


class DecisionLogger:
    def __init__(self, path: str | None = None, enabled: bool | None = None) -> None:
        self.path = Path(path or settings.decision_log_path)
        self.enabled = enabled if enabled is not None else settings.decision_log_enabled
        self._lock = asyncio.Lock()
        if self.enabled:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    async def log(
        self,
        *,
        request: ContextRequest,
        llm_raw_output: str,
        final_decision: ComfortDecision,
        rule_hits: list[RuleHit],
        latency_ms: float,
    ) -> None:
        if not self.enabled:
            return
        record: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "room_id": request.room_id,
            "user_id": request.user_id,
            "edge_id": request.edge_id,
            "input": request.model_dump(mode="json"),
            "llm_raw_output": llm_raw_output,
            "final_decision": final_decision.model_dump(mode="json"),
            "rule_hits": [
                {
                    "rule": h.rule,
                    "original_action": h.original_action,
                    "reason": h.reason,
                }
                for h in rule_hits
            ],
            "latency_ms": round(latency_ms, 2),
        }
        line = json.dumps(record, ensure_ascii=False) + "\n"
        async with self._lock:
            try:
                await asyncio.to_thread(self._append, line)
            except OSError as e:
                log.error("decision_log_write_failed", error=str(e))

    def _append(self, line: str) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
