"""Concrete LLM Provider Adapters.

Translates between SIP's agnostic LLMRequest/LLMResponse and provider APIs.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections.abc import AsyncGenerator
from typing import Any

import httpx

from sip.core.contracts.llm import (
    FinishReason,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    MessageRole,
    TokenUsage,
)
from sip.core.errors import ConfigurationError, LLMProviderError
from sip.core.logging import get_logger
from sip.core.protocols.llm import LLMProviderAdapter

logger = get_logger(__name__)


class GeminiProviderAdapter(LLMProviderAdapter):
    """Google Gemini LLM provider adapter."""

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")

    def _get_api_key(self) -> str:
        key = self.api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise ConfigurationError("GEMINI_API_KEY is not set in environment or config.")
        return key

    async def generate(self, request: LLMRequest) -> LLMResponse:
        key = self._get_api_key()
        start = time.perf_counter()

        requested_model = request.model_profile.model_id or "gemini-2.5-flash"
        # Candidate fallback models in case the primary encounters 503 (overloaded) or 429
        fallback_candidates = [
            requested_model,
            "gemini-2.5-flash",
            "gemini-2.0-flash",
            "gemini-1.5-flash",
            "gemini-3.1-flash-lite",
        ]
        # Deduplicate while preserving order
        models_to_try: list[str] = []
        for m in fallback_candidates:
            if m not in models_to_try:
                models_to_try.append(m)

        # Convert messages to Gemini contents format
        contents = []
        for msg in request.messages:
            role = "user" if msg.role in (MessageRole.USER, MessageRole.TOOL) else "model"
            if msg.role == MessageRole.SYSTEM:
                role = "user"
            contents.append({"role": role, "parts": [{"text": msg.content}]})

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
                "maxOutputTokens": request.max_output_tokens,
            },
        }

        last_error_text = ""
        last_status_code = 0
        last_model = requested_model

        async with httpx.AsyncClient(timeout=30.0) as client:
            for model_id in models_to_try:
                last_model = model_id
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={key}"
                for attempt in range(2):
                    try:
                        res = await client.post(url, json=payload)
                        if res.status_code == 200:
                            data = res.json()
                            content = data["candidates"][0]["content"]["parts"][0]["text"]
                            latency_ms = (time.perf_counter() - start) * 1000

                            return LLMResponse(
                                request_id=request.id,
                                content=content,
                                finish_reason=FinishReason.STOP,
                                usage=TokenUsage(
                                    input_tokens=data.get("usageMetadata", {}).get("promptTokenCount", 0),
                                    output_tokens=data.get("usageMetadata", {}).get("candidatesTokenCount", 0),
                                    total_tokens=data.get("usageMetadata", {}).get("totalTokenCount", 0),
                                ),
                                model_used=model_id,
                                provider=LLMProvider.GEMINI,
                                latency_ms=round(latency_ms, 2),
                            )
                        
                        last_status_code = res.status_code
                        last_error_text = res.text
                        # If 503 (high demand) or 429 (rate limit), back off and retry or switch model
                        if res.status_code in (503, 429):
                            logger.warning(
                                "Gemini model %s returned status %d (attempt %d). Retrying or trying fallback...",
                                model_id,
                                res.status_code,
                                attempt + 1,
                            )
                            await asyncio.sleep(1.5)
                            continue
                        else:
                            # 404 or other non-transient error, break to next model
                            break
                    except httpx.RequestError as exc:
                        last_error_text = str(exc)
                        await asyncio.sleep(1.0)

        raise LLMProviderError(
            f"Gemini API returned status {last_status_code}: {last_error_text}",
            provider="gemini",
            model=last_model,
        )

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
        # Fallback to single chunk for basic adapter
        response = await self.generate(request)
        yield response


class OllamaProviderAdapter(LLMProviderAdapter):
    """Local Ollama LLM provider adapter."""

    def __init__(self, base_url: str = "http://localhost:11434", timeout: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def generate(self, request: LLMRequest) -> LLMResponse:
        start = time.perf_counter()
        model_id = request.model_profile.model_id or "llama3"
        url = f"{self.base_url}/api/chat"

        messages = [
            {"role": msg.role.value, "content": msg.content}
            for msg in request.messages
        ]

        payload = {
            "model": model_id,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": request.temperature,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(url, json=payload)
                if res.status_code != 200:
                    raise LLMProviderError(
                        f"Ollama returned {res.status_code}: {res.text}",
                        provider="ollama",
                        model=model_id,
                    )
                data = res.json()
                content = data.get("message", {}).get("content", "")
                latency_ms = (time.perf_counter() - start) * 1000

                return LLMResponse(
                    request_id=request.id,
                    content=content,
                    finish_reason=FinishReason.STOP,
                    usage=TokenUsage(
                        input_tokens=data.get("prompt_eval_count", 0),
                        output_tokens=data.get("eval_count", 0),
                        total_tokens=(data.get("prompt_eval_count", 0) + data.get("eval_count", 0)),
                    ),
                    model_used=model_id,
                    provider=LLMProvider.OLLAMA,
                    latency_ms=round(latency_ms, 2),
                )
        except Exception as e:
            if not isinstance(e, LLMProviderError):
                raise LLMProviderError(
                    f"Ollama connection failed: {e!s}",
                    provider="ollama",
                    model=model_id,
                    cause=e,
                ) from e
            raise

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
        response = await self.generate(request)
        yield response

