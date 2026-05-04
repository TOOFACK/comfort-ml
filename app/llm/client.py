"""HTTP-клиент к OpenRouter chat.completions с ретраями."""

from __future__ import annotations

import asyncio

import httpx
import structlog

from app.config import settings

log = structlog.get_logger(__name__)


class OpenRouterError(RuntimeError):
    pass


class OpenRouterClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        temperature: float | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.model = model or settings.openrouter_model
        self.base_url = (base_url or settings.openrouter_base_url).rstrip("/")
        self.timeout = timeout if timeout is not None else settings.llm_timeout_seconds
        self.max_retries = (
            max_retries if max_retries is not None else settings.llm_max_retries
        )
        self.temperature = (
            temperature if temperature is not None else settings.llm_temperature
        )
        self._external_client = http_client is not None
        self._client = http_client or httpx.AsyncClient(timeout=self.timeout)

    async def aclose(self) -> None:
        if not self._external_client:
            await self._client.aclose()

    async def __aenter__(self) -> "OpenRouterClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.openrouter_referer,
            "X-Title": settings.openrouter_title,
        }

    async def chat(self, messages: list[dict[str, str]]) -> str:
        """Возвращает строку content от ассистента (ожидаем JSON-объект)."""
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
        }
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = await self._client.post(
                    url, json=payload, headers=self._headers()
                )
                if resp.status_code >= 500 or resp.status_code == 429:
                    raise OpenRouterError(
                        f"upstream {resp.status_code}: {resp.text[:200]}"
                    )
                resp.raise_for_status()
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise OpenRouterError(f"empty choices: {data}")
                content = choices[0].get("message", {}).get("content")
                if not isinstance(content, str) or not content.strip():
                    raise OpenRouterError(f"empty content: {data}")
                return content
            except (httpx.TimeoutException, httpx.TransportError, OpenRouterError) as e:
                last_err = e
                log.warning(
                    "llm_call_failed",
                    attempt=attempt,
                    max_retries=self.max_retries,
                    error=str(e),
                )
                if attempt >= self.max_retries:
                    break
                await asyncio.sleep(2**attempt * 0.5)
        raise OpenRouterError(f"openrouter call failed: {last_err}") from last_err
