"""Tests for Expert seeder and Expert CRUD API endpoints."""

from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from sip.api.server import app
from sip.core.contracts.experts import Expert, ExpertConfig, ExpertStatus
from sip.experts.seeder import DEFAULT_EXPERTS, seed_default_experts
from sip.infrastructure.database.models import ExpertModel
from sip.security.auth import APIKeyAuth, Role


@pytest.mark.asyncio
async def test_seed_default_experts_empty_db() -> None:
    session = AsyncMock()
    session.add = MagicMock()
    mock_result = MagicMock()
    empty_items: list[Any] = []
    mock_result.scalars.return_value.all.return_value = empty_items
    mock_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=mock_result)

    expert = await seed_default_experts(session)
    assert expert is not None
    assert expert.name == DEFAULT_EXPERTS[0]["name"]
    assert expert.status == ExpertStatus.ACTIVE
    assert session.commit.called


@pytest.mark.asyncio
async def test_seed_default_experts_already_seeded() -> None:
    session = AsyncMock()
    session.add = MagicMock()
    now = datetime.now(UTC)
    existing_expert = Expert(
        id=uuid4(),
        name="Existing Expert",
        slug="existing",
        description="Already in DB",
        status=ExpertStatus.ACTIVE,
    )
    existing_model = ExpertModel(
        id=existing_expert.id,
        name=existing_expert.name,
        slug=existing_expert.slug,
        description=existing_expert.description,
        status=existing_expert.status.value,
        config=existing_expert.config.model_dump(mode="json"),
        config_version=1,
        created_at=now,
        updated_at=now,
        activated_at=now,
    )
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [existing_model]
    mock_result.scalar_one_or_none.return_value = existing_model
    session.execute = AsyncMock(return_value=mock_result)

    expert = await seed_default_experts(session)
    assert expert.id == existing_expert.id
    assert expert.name == "Existing Expert"


def test_expert_crud_api_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_provider = APIKeyAuth()
    auth_provider.register_key("test_admin_key", "admin_user", Role.ADMIN)
    monkeypatch.setattr("sip.security.middleware.get_auth", lambda: auth_provider)
    headers = {"Authorization": "Bearer test_admin_key"}

    client = TestClient(app)

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    now = datetime.now(UTC)
    expert_id = uuid4()
    mock_expert_model = ExpertModel(
        id=expert_id,
        name="Go Expert",
        slug="go-expert",
        description="Go Language Specialist",
        status=ExpertStatus.DRAFT.value,
        config=ExpertConfig().model_dump(mode="json"),
        config_version=1,
        created_at=now,
        updated_at=now,
        activated_at=None,
    )

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalars.return_value.all.return_value = [mock_expert_model]
    mock_session.execute = AsyncMock(return_value=mock_result)

    import sip.api.dependencies

    app.dependency_overrides[sip.api.dependencies.get_db_session] = lambda: mock_session

    try:
        # 1. Create Expert
        resp = client.post(
            "/api/experts",
            json={
                "name": "Go Expert",
                "slug": "go-expert",
                "description": "Go Language Specialist",
                "system_prompt": "You are a Go Expert.",
            },
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Go Expert"
        assert resp.json()["status"] == "draft"

        # 2. List Experts
        resp_list = client.get("/api/experts", headers=headers)
        assert resp_list.status_code == 200
        assert len(resp_list.json()) >= 1

    finally:
        app.dependency_overrides.clear()
