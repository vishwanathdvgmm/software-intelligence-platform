"""Agent and LLM system unit tests."""

import pytest
from uuid import uuid4
from collections.abc import AsyncGenerator

from sip.core.contracts.tools import AgentExecution, AgentStatus, ToolPermission
from sip.core.contracts.llm import LLMRequest, LLMResponse, FinishReason, TokenUsage, LLMProvider
from typing import AsyncGenerator
from sip.core.protocols.llm import LLMProviderAdapter
from sip.llm.services import BasicLLMGateway
from sip.tools.services import BasicToolRegistry, BasicToolPermissionChecker, ToolOrchestrator
from sip.agent.services import BasicAgentPolicy, BasicAgentRuntime

class MockProviderAdapter:
    def __init__(self, finish_reason: FinishReason = FinishReason.STOP) -> None:
        self.finish_reason = finish_reason

    async def generate(self, request: LLMRequest) -> LLMResponse:
        return LLMResponse(
            request_id=request.id,
            content="Simulated response",
            finish_reason=self.finish_reason,
            usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
            model_used=request.model_profile.model_id,
            provider=LLMProvider.OLLAMA,
        )

    async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
        yield await self.generate(request)

@pytest.fixture
def gateway() -> BasicLLMGateway:
    gw = BasicLLMGateway()
    gw.register_provider(LLMProvider.OLLAMA.value, MockProviderAdapter())
    return gw

@pytest.fixture
def orchestrator() -> ToolOrchestrator:
    registry = BasicToolRegistry()
    checker = BasicToolPermissionChecker()
    return ToolOrchestrator(registry, checker)

@pytest.fixture
def policy() -> BasicAgentPolicy:
    return BasicAgentPolicy(max_iterations=3, max_tool_calls=5)

@pytest.mark.asyncio
async def test_agent_runtime_basic_completion(gateway: BasicLLMGateway, orchestrator: ToolOrchestrator, policy: BasicAgentPolicy) -> None:
    runtime = BasicAgentRuntime(gateway, orchestrator, policy)
    
    context = {
        "expert_id": str(uuid4()),
        "expert_name": "Test Expert",
        "version_number": 1
    }
    
    execution = await runtime.run(context, "Hello")
    assert execution.status == AgentStatus.COMPLETED
    assert execution.steps_taken == 1
    assert execution.tokens_used == 20

@pytest.mark.asyncio
async def test_agent_runtime_tool_call_loop(orchestrator: ToolOrchestrator, policy: BasicAgentPolicy) -> None:
    gw = BasicLLMGateway()
    # Mock returning TOOL_CALL continuously
    gw.register_provider(LLMProvider.OLLAMA.value, MockProviderAdapter(finish_reason=FinishReason.TOOL_CALL))
    
    runtime = BasicAgentRuntime(gw, orchestrator, policy)
    
    context = {
        "expert_id": str(uuid4()),
        "expert_name": "Test Expert",
        "version_number": 1
    }
    
    execution = await runtime.run(context, "Do it")
    
    # It should hit the tool call loop logic and exhaust max_iterations (which is 3 for this policy)
    assert execution.steps_taken == 3
    assert execution.status == AgentStatus.STEP_LIMIT_EXCEEDED

@pytest.mark.asyncio
async def test_agent_runtime_cancellation(orchestrator: ToolOrchestrator, policy: BasicAgentPolicy) -> None:
    import asyncio
    gw = BasicLLMGateway()
    
    class MockHangingAdapter:
        async def generate(self, request: LLMRequest) -> LLMResponse:
            await asyncio.sleep(2.0)
            return LLMResponse(
                request_id=request.id,
                content="Done",
                finish_reason=FinishReason.STOP,
                usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
                model_used="llama3",
                provider=LLMProvider.OLLAMA,
            )
            
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
            yield await self.generate(request)
            
    gw.register_provider(LLMProvider.OLLAMA.value, MockHangingAdapter())
    
    runtime = BasicAgentRuntime(gw, orchestrator, policy)
    context = {"expert_id": str(uuid4()), "expert_name": "Test", "version_number": 1}
    
    async def run_agent() -> AgentExecution:
        return await runtime.run(context, "Do it")
        
    task = asyncio.create_task(run_agent())
    await asyncio.sleep(0.01)
    task.cancel()
    
    with pytest.raises(asyncio.CancelledError):
        await task

@pytest.mark.asyncio
async def test_agent_runtime_tool_recovery(orchestrator: ToolOrchestrator, policy: BasicAgentPolicy) -> None:
    # We want to test that the loop continues and the LLM can "recover" from tool calls
    gw = BasicLLMGateway()
    
    class MockRecoveringAdapter:
        def __init__(self) -> None:
            self.calls = 0
            
        async def generate(self, request: LLMRequest) -> LLMResponse:
            self.calls += 1
            from sip.core.contracts.llm import LLMResponse, FinishReason, TokenUsage
            if self.calls == 1:
                # Ask for tool call
                return LLMResponse(
                    request_id=request.id,
                    content="",
                    finish_reason=FinishReason.TOOL_CALL,
                    usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
                    model_used="llama3",
                    provider=LLMProvider.OLLAMA,
                )
            else:
                # Second call recovers
                return LLMResponse(
                    request_id=request.id,
                    content="Recovered",
                    finish_reason=FinishReason.STOP,
                    usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
                    model_used="llama3",
                    provider=LLMProvider.OLLAMA,
                )
                
        async def stream(self, request: LLMRequest) -> AsyncGenerator[LLMResponse, None]:
            yield await self.generate(request)
            
    adapter = MockRecoveringAdapter()
    gw.register_provider(LLMProvider.OLLAMA.value, adapter)
    
    # Increase max iterations to allow loop to continue
    policy = BasicAgentPolicy(max_iterations=5, max_tool_calls=5)
    runtime = BasicAgentRuntime(gw, orchestrator, policy)
    context = {"expert_id": str(uuid4()), "expert_name": "Test"}
    
    execution = await runtime.run(context, "Do it")
    
    # It should have made 2 steps and recovered successfully
    assert adapter.calls == 2
    assert execution.steps_taken == 2
    assert execution.status == AgentStatus.COMPLETED

