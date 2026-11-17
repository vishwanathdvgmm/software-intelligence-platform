"""LLM domain implementations — Phase 7."""

import logging
from typing import AsyncGenerator
from collections.abc import AsyncGenerator as AsyncGen

from sip.core.contracts.llm import LLMRequest, LLMResponse
from sip.core.protocols.llm import LLMProviderAdapter, LLMGateway
from sip.core.errors import (
    LLMError,
    LLMRateLimitError,
    LLMProviderError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)


class BasicLLMGateway:
    """Basic routing gateway for LLMs."""

    def __init__(self) -> None:
        self._providers: dict[str, LLMProviderAdapter] = {}
        self._default_provider: str | None = None

    def register_provider(self, name: str, adapter: LLMProviderAdapter, is_default: bool = False) -> None:
        self._providers[name] = adapter
        if is_default or not self._default_provider:
            self._default_provider = name

    def _get_provider(self, request: LLMRequest) -> LLMProviderAdapter:
        # Route to provider defined in the model_profile
        provider_name = request.model_profile.provider.value
        
        if provider_name in self._providers:
            return self._providers[provider_name]
        
        if self._default_provider and self._default_provider in self._providers:
            return self._providers[self._default_provider]
            
        raise ValueError(f"No suitable LLM provider found for {provider_name}.")

    async def generate(self, request: LLMRequest, timeout: float = 30.0, max_retries: int = 3) -> LLMResponse:
        """Route request and execute."""
        import asyncio
        provider = self._get_provider(request)
        
        for attempt in range(max_retries):
            try:
                # We enforce timeout here in the gateway
                return await asyncio.wait_for(provider.generate(request), timeout=timeout)
            except asyncio.TimeoutError as e:
                logger.error(f"Provider generation timed out: {e}")
                if attempt == max_retries - 1:
                    raise LLMTimeoutError(f"Timeout after {max_retries} attempts", provider=provider.__class__.__name__) from e
            except asyncio.CancelledError:
                logger.warning("Provider generation cancelled")
                raise
            except (LLMRateLimitError, LLMProviderError) as e:
                logger.warning(f"Retryable provider error: {e}")
                if attempt == max_retries - 1:
                    raise
                await asyncio.sleep(2 ** attempt)
            except Exception as e:
                logger.error(f"Non-retryable provider error: {e}")
                raise LLMError(f"Generation failed: {e}", provider=provider.__class__.__name__) from e
                
        raise LLMError("Exhausted retries")

    async def stream(self, request: LLMRequest) -> AsyncGen[LLMResponse, None]:
        """Route request and stream."""
        provider = self._get_provider(request)
        try:
            async for response in provider.stream(request):
                yield response
        except Exception as e:
            logger.error(f"Provider streaming failed: {e}")
            raise
