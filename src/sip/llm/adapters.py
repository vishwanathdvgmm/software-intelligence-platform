"""Concrete LLM Provider Adapters.

Translates between SIP's agnostic LLMRequest/LLMResponse and provider APIs.
"""

from __future__ import annotations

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

        model_id = request.model_profile.model_id or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={key}"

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

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(url, json=payload)
                if res.status_code != 200:
                    raise LLMProviderError(
                        f"Gemini API returned status {res.status_code}: {res.text}",
                        provider="gemini",
                        model=model_id,
                    )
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
        except Exception as e:
            if not isinstance(e, LLMProviderError):
                raise LLMProviderError(
                    f"Gemini generation failed: {e!s}",
                    provider="gemini",
                    model=model_id,
                    cause=e,
                ) from e
            raise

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

