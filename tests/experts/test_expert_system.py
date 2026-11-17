"""Expert system unit tests."""

import pytest
from datetime import datetime, UTC
from typing import Any
from uuid import UUID, uuid4

from sip.core.contracts.experts import (
    Expert,
    ExpertConfig,
    ExpertStatus,
    ExpertVersion,
    RetrievalConfig,
    EvidenceConfig,
    VersionPolicy,
)
from sip.core.errors import (
    ExpertNotFoundError,
    ExpertStateError,
    ValidationError,
    ExpertNotReadyError,
)
from sip.experts.services import (
    BasicExpertValidator,
    BasicExpertBuilder,
    BasicExpertLifecycle,
    BasicExpertExecutionBoundary,
)

# --- Mocks ---

class MockExpertRepository:
    def __init__(self) -> None:
        self.experts: dict[UUID, Expert] = {}

    async def get(self, expert_id: UUID) -> Expert | None:
        return self.experts.get(expert_id)

    async def get_by_slug(self, slug: str) -> Expert | None:
        for expert in self.experts.values():
            if expert.slug == slug:
                return expert
        return None

    async def save(self, expert: Expert) -> None:
        self.experts[expert.id] = expert

    async def list_active(self) -> list[Expert]:
        return [e for e in self.experts.values() if e.status == ExpertStatus.ACTIVE]


class MockExpertVersionRepository:
    def __init__(self) -> None:
        self.versions: dict[UUID, list[ExpertVersion]] = {}

    async def save(self, version: ExpertVersion) -> None:
        if version.expert_id not in self.versions:
            self.versions[version.expert_id] = []
        self.versions[version.expert_id].append(version)

    async def get_latest(self, expert_id: UUID) -> ExpertVersion | None:
        versions = self.versions.get(expert_id, [])
        if not versions:
            return None
        return sorted(versions, key=lambda v: v.version_number)[-1]
        
    async def list_by_expert(self, expert_id: UUID) -> list[ExpertVersion]:
        return sorted(self.versions.get(expert_id, []), key=lambda v: v.version_number)


# --- Tests ---

def test_expert_validator() -> None:
    validator = BasicExpertValidator()
    
    # Valid config
    config = ExpertConfig()
    validator.validate_config(config)

    # Invalid: pinned policy without pinned_version
    with pytest.raises(ValidationError):
        bad_config = ExpertConfig(version_policy=VersionPolicy.PINNED)
        validator.validate_config(bad_config)

    # Invalid: pinned version without pinned policy
    with pytest.raises(ValidationError):
        bad_config = ExpertConfig(version_policy=VersionPolicy.LATEST_ONLY, pinned_version="1.0")
        validator.validate_config(bad_config)

def test_expert_builder() -> None:
    validator = BasicExpertValidator()
    builder = BasicExpertBuilder(validator)

    config = ExpertConfig()
    expert = builder.build_expert("Test Expert", "test-expert", "Description", config)
    
    assert expert.name == "Test Expert"
    assert expert.slug == "test-expert"
    assert expert.status == ExpertStatus.DRAFT
    assert expert.config_version == 1

    version = builder.build_version(expert, "Initial creation")
    assert version.expert_id == expert.id
    assert version.version_number == 1
    assert version.change_reason == "Initial creation"
    
    # Prove reproducibility (config can be dumped and loaded exactly)
    assert expert.config.model_dump() == version.config_snapshot.model_dump()


@pytest.mark.asyncio
async def test_expert_lifecycle_transitions() -> None:
    repo = MockExpertRepository()
    v_repo = MockExpertVersionRepository()
    builder = BasicExpertBuilder(BasicExpertValidator())
    lifecycle = BasicExpertLifecycle(repo, v_repo, builder)

    # 1. Create and save draft
    expert = builder.build_expert("Test", "test", "Desc", ExpertConfig())
    await repo.save(expert)

    # 2. Invalid transition: DRAFT -> ACTIVE
    with pytest.raises(ExpertStateError):
        await lifecycle.transition(expert.id, ExpertStatus.ACTIVE)

    # 3. Valid transition: DRAFT -> CONFIGURING -> BUILDING -> VALIDATING -> READY -> ACTIVE
    expert = await lifecycle.transition(expert.id, ExpertStatus.CONFIGURING)
    assert expert.status == ExpertStatus.CONFIGURING
    
    expert = await lifecycle.transition(expert.id, ExpertStatus.BUILDING)
    expert = await lifecycle.transition(expert.id, ExpertStatus.VALIDATING)
    expert = await lifecycle.transition(expert.id, ExpertStatus.READY)
    
    # 4. Activate expert (should create active version)
    expert = await lifecycle.transition(expert.id, ExpertStatus.ACTIVE)
    assert expert.status == ExpertStatus.ACTIVE
    assert expert.activated_at is not None

    # Check version created on activation
    latest_v = await v_repo.get_latest(expert.id)
    assert latest_v is not None
    assert latest_v.version_number == 1

    # 5. Idempotency of transition
    expert = await lifecycle.transition(expert.id, ExpertStatus.ACTIVE)
    assert expert.status == ExpertStatus.ACTIVE


@pytest.mark.asyncio
async def test_expert_versioning_immutability() -> None:
    repo = MockExpertRepository()
    v_repo = MockExpertVersionRepository()
    builder = BasicExpertBuilder(BasicExpertValidator())
    lifecycle = BasicExpertLifecycle(repo, v_repo, builder)

    expert = builder.build_expert("Test", "test", "Desc", ExpertConfig())
    await repo.save(expert)
    
    # Update config
    new_config = ExpertConfig(evidence=EvidenceConfig(min_evidence_count=2))
    updated_expert = await lifecycle.update_config(expert.id, new_config, "Update min evidence")
    
    assert updated_expert.config_version == 2
    assert updated_expert.config.evidence.min_evidence_count == 2
    
    latest_v = await v_repo.get_latest(expert.id)
    assert latest_v is not None
    assert latest_v.version_number == 2
    assert latest_v.config_snapshot.evidence.min_evidence_count == 2
    
    # Historical version lookup (V1 was not created because it wasn't active, wait! 
    # update_config always saves a new version.)
    versions = v_repo.versions[expert.id]
    assert len(versions) == 1  # Because V1 wasn't saved on build, it was saved on update
    assert versions[0].version_number == 2


@pytest.mark.asyncio
async def test_expert_execution_boundary() -> None:
    repo = MockExpertRepository()
    v_repo = MockExpertVersionRepository()
    builder = BasicExpertBuilder(BasicExpertValidator())
    lifecycle = BasicExpertLifecycle(repo, v_repo, builder)
    boundary = BasicExpertExecutionBoundary(repo, v_repo)

    expert = builder.build_expert("Test", "test", "Desc", ExpertConfig())
    await repo.save(expert)

    # 1. Not queryable
    with pytest.raises(ExpertNotReadyError):
        await boundary.prepare_execution_context(expert.id)

    # 2. Make queryable
    await lifecycle.transition(expert.id, ExpertStatus.CONFIGURING)
    await lifecycle.transition(expert.id, ExpertStatus.BUILDING)
    await lifecycle.transition(expert.id, ExpertStatus.VALIDATING)
    await lifecycle.transition(expert.id, ExpertStatus.READY)
    await lifecycle.transition(expert.id, ExpertStatus.ACTIVE)

    # 3. Execution boundary produces context
    context = await boundary.prepare_execution_context(expert.id)
    assert context["expert_id"] == str(expert.id)
    assert context["expert_name"] == "Test"
    assert context["version_number"] == 1
    assert "config" in context
