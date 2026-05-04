"""FastAPI-приложение comfort-ml."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

import structlog
from fastapi import FastAPI, HTTPException

from app.config import settings
from app.llm.client import OpenRouterClient
from app.llm.parser import call_and_parse
from app.llm.prompt import build_messages
from app.logging.decision_log import DecisionLogger
from app.rules.safety import apply_safety_rules
from app.schemas import ContextRequest
from app.schemas.output import ComfortDecision

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
)
log = structlog.get_logger("comfort-ml")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.llm_client = OpenRouterClient()
    app.state.decision_logger = DecisionLogger()
    log.info(
        "service_started",
        model=settings.openrouter_model,
        log_enabled=settings.decision_log_enabled,
    )
    try:
        yield
    finally:
        await app.state.llm_client.aclose()


app = FastAPI(title="comfort-ml", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/predict", response_model=ComfortDecision)
async def predict(request: ContextRequest) -> ComfortDecision:
    if not settings.openrouter_api_key:
        raise HTTPException(
            status_code=503, detail="OPENROUTER_API_KEY is not configured"
        )

    messages = build_messages(request)
    started = time.perf_counter()

    decision, raw = await call_and_parse(app.state.llm_client, messages)
    final, hits = apply_safety_rules(decision, request)

    latency_ms = (time.perf_counter() - started) * 1000.0

    await app.state.decision_logger.log(
        request=request,
        llm_raw_output=raw,
        final_decision=final,
        rule_hits=hits,
        latency_ms=latency_ms,
    )

    log.info(
        "predict",
        room_id=request.room_id,
        action=final.recommendation.action,
        comfort_class=final.comfort_class,
        confidence=final.confidence,
        rule_hits=[h.rule for h in hits],
        latency_ms=round(latency_ms, 2),
    )

    return final
