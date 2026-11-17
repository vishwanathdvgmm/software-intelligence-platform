"""Expert domain implementations — Phase 6."""

import logging
from typing import Any
from uuid import UUID

from sip.core.contracts.experts import (
    EXPERT_VALID_TRANSITIONS,
    Expert,
    ExpertConfig,
    ExpertStatus,
    ExpertVersion,
    VersionPolicy,
)
from sip.core.errors import (
    ExpertNotFoundError,
    ExpertStateError,
    ValidationError,
    ExpertNotReadyError,
)
from sip.core.protocols.experts import (
    ExpertBuilder,
    ExpertExecutionBoundary,
    ExpertLifecycle,
    ExpertValidator,
)
from sip.core.protocols.repositories import ExpertRepository, ExpertVersionRepository

logger = logging.getLogger(__name__)


class BasicExpertValidator(ExpertValidator):
    """Validates Expert definitions and configurations."""

    def validate_config(self, config: ExpertConfig) -> None:
        """Validate an expert configuration."""
        if config.version_policy == VersionPolicy.PINNED and not config.pinned_version:
            raise ValidationError(
                "Pinned version policy requires a pinned_version to be set.",
                field="pinned_version",
            )
        if config.version_policy != VersionPolicy.PINNED and config.pinned_version:
            raise ValidationError(
                "Pinned version can only be set when version_policy is PINNED.",
                field="pinned_version",
            )


class BasicExpertBuilder(ExpertBuilder):
    """Constructs valid Experts and ExpertVersions."""

    def __init__(self, validator: ExpertValidator) -> None:
        self.validator = validator

    def build_expert(self, name: str, slug: str, description: str, config: ExpertConfig) -> Expert:
        """Construct a new Expert definition."""
        self.validator.validate_config(config)
        return Expert(
            name=name,
            slug=slug,
            description=description,
            config=config,
            status=ExpertStatus.DRAFT,
            config_version=1,
        )

    def build_version(self, expert: Expert, change_reason: str) -> ExpertVersion:
        """Construct a new ExpertVersion for the given expert."""
        self.validator.validate_config(expert.config)
        return ExpertVersion(
            expert_id=expert.id,
            version_number=expert.config_version,
            config_snapshot=expert.config,
            change_reason=change_reason,
        )


class BasicExpertLifecycle(ExpertLifecycle):
    """Manages Expert state transitions."""

    def __init__(
        self,
        repository: ExpertRepository,
        version_repository: ExpertVersionRepository,
        builder: ExpertBuilder,
    ) -> None:
        self.repository = repository
        self.version_repository = version_repository
        self.builder = builder

    async def transition(self, expert_id: UUID, target_status: ExpertStatus) -> Expert:
        """Transition an expert to a new status."""
        expert = await self.repository.get(expert_id)
        if not expert:
            raise ExpertNotFoundError(f"Expert {expert_id} not found.", expert_id=str(expert_id))

        if target_status == expert.status:
            return expert  # Idempotent

        allowed = EXPERT_VALID_TRANSITIONS.get(expert.status, frozenset())
        if target_status not in allowed:
            raise ExpertStateError(
                f"Invalid transition from {expert.status} to {target_status}.",
                expert_id=str(expert_id),
            )

        # Apply specific logic based on transition
        update_dict: dict[str, Any] = {"status": target_status}
        if target_status == ExpertStatus.CONFIGURING:
            # We don't bump version purely on transitioning state, 
            # but if it was active and we're disabling or modifying, we might.
            pass
        elif target_status == ExpertStatus.ACTIVE:
            update_dict["activated_at"] = expert.updated_at
            
            # Ensure there is an active version snapshot for the current config
            latest_version = await self.version_repository.get_latest(expert.id)
            if not latest_version or latest_version.version_number != expert.config_version:
                new_version = self.builder.build_version(expert, "Activated")
                await self.version_repository.save(new_version)

        expert = expert.model_copy(update=update_dict)
        await self.repository.save(expert)
        return expert

    async def update_config(self, expert_id: UUID, config: ExpertConfig, change_reason: str) -> Expert:
        """Update an expert's configuration, bumping the version and state if active."""
        expert = await self.repository.get(expert_id)
        if not expert:
            raise ExpertNotFoundError(f"Expert {expert_id} not found.", expert_id=str(expert_id))

        # We can update config in any state, but if it is active, we might move to UPDATING.
        # Wait, the builder property doesn't exist in the interface, so use the specific builder type
        # Or just use the passed config. But we know validator is needed.
        if hasattr(self.builder, "validator"):
            self.builder.validator.validate_config(config)

        expert = expert.model_copy(update={
            "config": config,
            "config_version": expert.config_version + 1
        })
        
        new_version = self.builder.build_version(expert, change_reason)
        await self.version_repository.save(new_version)
        
        await self.repository.save(expert)
        return expert


class BasicExpertExecutionBoundary(ExpertExecutionBoundary):
    """Execution boundary that resolves the active ExpertVersion."""

    def __init__(self, repository: ExpertRepository, version_repository: ExpertVersionRepository) -> None:
        self.repository = repository
        self.version_repository = version_repository

    async def prepare_execution_context(self, expert_id: UUID) -> dict[str, Any]:
        """Resolve the active ExpertVersion and prepare canonical execution boundaries."""
        expert = await self.repository.get(expert_id)
        if not expert:
            raise ExpertNotFoundError(f"Expert {expert_id} not found.", expert_id=str(expert_id))

        if not expert.is_queryable():
            raise ExpertNotReadyError(
                f"Expert {expert_id} is not queryable (status: {expert.status}).",
                expert_id=str(expert_id),
            )

        version = await self.version_repository.get_latest(expert_id)
        if not version:
            raise ExpertNotFoundError(
                f"No active ExpertVersion found for {expert_id}.", expert_id=str(expert_id)
            )

        # M5 produces the execution boundary context for M6 without executing it.
        return {
            "expert_id": str(expert.id),
            "expert_name": expert.name,
            "version_number": version.version_number,
            "config": version.config_snapshot.model_dump(),
        }
