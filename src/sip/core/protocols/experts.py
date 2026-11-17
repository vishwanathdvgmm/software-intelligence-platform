"""Expert domain protocols — Phase 6.

These protocols define the boundary for building, validating, and managing
the lifecycle of an Expert, without leaking Agent or LLM runtime details.
"""

from typing import Protocol, Any
from uuid import UUID

from sip.core.contracts.experts import Expert, ExpertConfig, ExpertVersion, ExpertStatus

class ExpertValidator(Protocol):
    """Protocol for validating an Expert definition and configuration."""

    def validate_config(self, config: ExpertConfig) -> None:
        """Validate an expert configuration. Raises ValidationError if invalid."""
        ...

class ExpertBuilder(Protocol):
    """Protocol for constructing valid Experts and ExpertVersions."""

    def build_expert(self, name: str, slug: str, description: str, config: ExpertConfig) -> Expert:
        """Construct a new Expert definition (does not persist)."""
        ...

    def build_version(self, expert: Expert, change_reason: str) -> ExpertVersion:
        """Construct a new ExpertVersion for the given expert."""
        ...

class ExpertLifecycle(Protocol):
    """Protocol for managing Expert state transitions."""

    async def transition(self, expert_id: UUID, target_status: ExpertStatus) -> Expert:
        """Transition an expert to a new status.
        
        Raises ExpertStateError if the transition is invalid.
        Raises ExpertNotFoundError if the expert does not exist.
        """
        ...

class ExpertExecutionBoundary(Protocol):
    """Protocol defining how later phases execute an expert without leaking M6."""

    async def prepare_execution_context(self, expert_id: UUID) -> dict[str, Any]:
        """Resolve the active ExpertVersion and prepare canonical execution boundaries.
        
        This will be consumed by M6 Agent Runtime.
        Returns a dictionary or context object (M6 will define exact schema).
        """
        ...
