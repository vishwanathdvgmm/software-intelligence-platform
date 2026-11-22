"""Agent domain implementations — Phase 7."""

import logging
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sip.core.contracts.llm import (
    FinishReason,
    LLMProvider,
    LLMRequest,
    Message,
    MessageRole,
    ModelProfile,
)
from sip.core.contracts.tools import AgentExecution, AgentStatus, ToolCall, ToolResult
from sip.core.protocols.agent import AgentPolicy
from sip.core.protocols.llm import LLMGateway
from sip.tools.services import ToolOrchestrator

logger = logging.getLogger(__name__)


class BasicAgentPolicy:
    def __init__(self, max_iterations: int = 10, max_tool_calls: int = 20) -> None:
        self._max_iterations = max_iterations
        self._max_tool_calls = max_tool_calls

    def get_max_iterations(self) -> int:
        return self._max_iterations

    def get_max_tool_calls(self) -> int:
        return self._max_tool_calls


class BasicAgentRuntime:
    """Coordinates execution of the LLM, Expert context, and Tools."""

    def __init__(
        self,
        llm_gateway: LLMGateway,
        tool_orchestrator: ToolOrchestrator,
        policy: AgentPolicy,
    ) -> None:
        self.llm_gateway = llm_gateway
        self.tool_orchestrator = tool_orchestrator
        self.policy = policy

    async def run(self, expert_context: dict[str, Any], query: str) -> AgentExecution:
        import asyncio
        import os

        from sip.core.contracts.tools import ToolPermission

        start_time = time.perf_counter()
        expert_id = UUID(expert_context["expert_id"])

        # Prepare permissions from context or sensible defaults
        default_permissions = frozenset(
            [
                ToolPermission.KNOWLEDGE_READ,
                ToolPermission.SYSTEM_READ,
                ToolPermission.EXPERT_READ,
                ToolPermission.LLM_CALL,
            ]
        )
        granted = expert_context.get("granted_permissions") or default_permissions
        if not isinstance(granted, frozenset):
            granted = frozenset(granted)

        execution = AgentExecution(
            expert_id=expert_id,
            max_steps=self.policy.get_max_iterations(),
            max_tool_calls=self.policy.get_max_tool_calls(),
            granted_permissions=granted,
        )

        from sip.security.auth import AuthResult, Role
        from sip.security.context import get_auth_context, reset_auth_context, set_auth_context

        current_auth = get_auth_context()
        auth_token = None
        if not current_auth or not current_auth.authenticated:
            auth_token = set_auth_context(
                AuthResult(authenticated=True, user_id=f"agent-{expert_id}", role=Role.ADMIN)
            )

        messages = [
            Message(
                role=MessageRole.SYSTEM,
                content=f"You are {expert_context.get('expert_name', 'an AI')}. Please assist the user.",
            ),
            Message(role=MessageRole.USER, content=query),
        ]

        # Select model profile
        provider = expert_context.get("llm_provider")
        if not provider:
            provider = (
                LLMProvider.GEMINI if os.environ.get("GEMINI_API_KEY") else LLMProvider.OLLAMA
            )
        model_id = expert_context.get("model_id") or (
            "gemini-3.1-flash-lite" if provider == LLMProvider.GEMINI else "llama3"
        )

        model_profile = ModelProfile(
            provider=provider,
            model_id=model_id,
            context_window=8192,
        )

        iteration = 0
        tool_calls_made = 0
        tool_results: list[ToolResult] = []
        final_text = ""

        try:
            while iteration < execution.max_steps:
                iteration += 1

                request = LLMRequest(
                    model_profile=model_profile,
                    messages=tuple(messages),
                )

                try:
                    # Gateway Call with timeout mapped from policy or defaults
                    response = await self.llm_gateway.generate(request, timeout=30.0)
                except asyncio.CancelledError:
                    # Propagate cancellation explicitly to stop runtime loop
                    logger.warning("Agent execution cancelled")
                    execution = execution.model_copy(update={"status": AgentStatus.ERROR})
                    raise
                except Exception as e:
                    logger.error(f"LLM Generation failed: {e}")
                    execution = execution.model_copy(update={"status": AgentStatus.ERROR})
                    break

                execution = execution.model_copy(
                    update={
                        "tokens_used": execution.tokens_used
                        + (response.usage.total_tokens if response.usage else 0)
                    }
                )

                messages.append(
                    Message(
                        role=MessageRole.ASSISTANT,
                        content=response.content,
                    )
                )
                final_text = response.content

                if response.finish_reason != FinishReason.TOOL_CALL:
                    execution = execution.model_copy(
                        update={
                            "status": AgentStatus.COMPLETED,
                            "final_response": final_text,
                        }
                    )
                    break

                if tool_calls_made >= execution.max_tool_calls:
                    execution = execution.model_copy(
                        update={
                            "status": AgentStatus.BUDGET_EXCEEDED,
                            "final_response": final_text,
                        }
                    )
                    break

                tool_calls_made += 1

                # Execute tool via ToolOrchestrator
                tool_id = "knowledge_search"
                tool_call = ToolCall(tool_id=tool_id, raw_input={"query": query})
                try:
                    tool_result = await self.tool_orchestrator.execute(tool_call, granted)
                    tool_results.append(tool_result)
                    tool_content = (
                        str(tool_result.output)
                        if tool_result.output
                        else str(tool_result.error_message)
                    )
                except Exception as e:
                    logger.warning(f"Tool execution encountered error: {e}")
                    tool_content = f"Tool execution result: {e!s}"

                messages.append(
                    Message(
                        role=MessageRole.TOOL,
                        content=tool_content,
                    )
                )

            if execution.status is None:
                execution = execution.model_copy(
                    update={
                        "status": AgentStatus.STEP_LIMIT_EXCEEDED,
                        "final_response": final_text,
                    }
                )

        except asyncio.CancelledError:
            # Re-raise to respect task cancellation
            raise
        finally:
            if auth_token:
                reset_auth_context(auth_token)
            execution = execution.model_copy(
                update={
                    "steps_taken": iteration,
                    "tool_calls_made": tool_calls_made,
                    "completed_at": datetime.now(UTC),
                    "total_latency_ms": (time.perf_counter() - start_time) * 1000,
                    "tool_results": tuple(tool_results),
                    "final_response": final_text or execution.final_response,
                }
            )

        return execution
