"""LLM Gateway tests covering retry, timeout, and cancellation."""

import asyncio
import pytest
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock

from sip.core.contracts.llm import LLMRequest, ModelProfile, LLMProvider, LLMResponse, FinishReason, TokenUsage
from sip.core.errors import LLMRateLimitError, LLMTimeoutError, LLMError
from sip.llm.services import BasicLLMGateway

class MockFailingAdapter:
    def __init__(self, failure_sequence: list[Exception | None]) -> None:
        self.failure_sequence = failure_sequence
        self.call_count = 0

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if self.call_count < len(self.failure_sequence):
            err = self.failure_sequence[self.call_count]
            self.call_count += 1
            if err:
                raise err
        return LLMResponse(
            request_id=request.id,
            content="Success",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
            model_used=request.model_profile.model_id,
            provider=LLMProvider.OLLAMA,
        )

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
        yield await self.generate(request)
        
class MockTimeoutAdapter:
    async def generate(self, request: LLMRequest) -> LLMResponse:
        await asyncio.sleep(2.0)
        return LLMResponse(
            request_id=request.id,
            content="Done",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
            model_used=request.model_profile.model_id,
            provider=LLMProvider.OLLAMA,
        )

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
        yield await self.generate(request)

@pytest.fixture
def gateway() -> BasicLLMGateway:
    return BasicLLMGateway()
    
@pytest.fixture
def request_fixture() -> LLMRequest:
    profile = ModelProfile(provider=LLMProvider.OLLAMA, model_id="llama3", context_window=2000)
    return LLMRequest(model_profile=profile, messages=())

@pytest.mark.asyncio
async def test_gateway_retry_success(gateway: BasicLLMGateway, request_fixture: LLMRequest) -> None:
    # Fails twice with rate limit, then succeeds
    adapter = MockFailingAdapter([LLMRateLimitError("Rate limited"), LLMRateLimitError("Rate limited")])
    gateway.register_provider(LLMProvider.OLLAMA.value, adapter)
    
    # We patch sleep to avoid actual wait in tests
    with pytest.MonkeyPatch.context() as m:
        m.setattr(asyncio, "sleep", AsyncMock())
        result = await gateway.generate(request_fixture, max_retries=3)
        assert result.content == "Success"
        assert adapter.call_count == 2
        
@pytest.mark.asyncio
async def test_gateway_retry_exhausted(gateway: BasicLLMGateway, request_fixture: LLMRequest) -> None:
    # Fails 3 times (exhausting max_retries=3)
    adapter = MockFailingAdapter([LLMRateLimitError("1"), LLMRateLimitError("2"), LLMRateLimitError("3")])
    gateway.register_provider(LLMProvider.OLLAMA.value, adapter)
    
    with pytest.MonkeyPatch.context() as m:
        m.setattr(asyncio, "sleep", AsyncMock())
        with pytest.raises(LLMRateLimitError):
            await gateway.generate(request_fixture, max_retries=3)

@pytest.mark.asyncio
async def test_gateway_non_retryable_error(gateway: BasicLLMGateway, request_fixture: LLMRequest) -> None:
    # Fails immediately with a generic exception (not rate limit or provider error)
    adapter = MockFailingAdapter([ValueError("Bad value")])
    gateway.register_provider(LLMProvider.OLLAMA.value, adapter)
    
    with pytest.raises(LLMError, match="Generation failed"):
        await gateway.generate(request_fixture)

@pytest.mark.asyncio
async def test_gateway_timeout(gateway: BasicLLMGateway, request_fixture: LLMRequest) -> None:
    adapter = MockTimeoutAdapter()
    gateway.register_provider(LLMProvider.OLLAMA.value, adapter)
    
    with pytest.raises(LLMTimeoutError):
        # Extremely short timeout
        await gateway.generate(request_fixture, timeout=0.01)

@pytest.mark.asyncio
async def test_gateway_cancellation(gateway: BasicLLMGateway, request_fixture: LLMRequest) -> None:
    adapter = MockTimeoutAdapter()
    gateway.register_provider(LLMProvider.OLLAMA.value, adapter)
    
    async def run_gateway() -> LLMResponse:
        return await gateway.generate(request_fixture, timeout=5.0)
        
    task = asyncio.create_task(run_gateway())
    
    # Yield to let the task start and hit sleep
    await asyncio.sleep(0.01)
    
    task.cancel()
    
    with pytest.raises(asyncio.CancelledError):
        await task
