"""Agent Runtime protocols — Phase 7."""

from typing import Protocol, Any
from uuid import UUID

from sip.core.contracts.tools import AgentExecution

class AgentPolicy(Protocol):
    """Protocol for Agent Policy constraints."""

    def get_max_iterations(self) -> int:
        ...

    def get_max_tool_calls(self) -> int:
        ...

class AgentRuntime(Protocol):
    """Protocol for executing bounded agents."""

    async def run(self, expert_context: dict[str, Any], query: str) -> AgentExecution:
        """Run the agent loop for the given expert context and query.
        
        Must return a final AgentExecution representing the bounded state.
        """
        ...
