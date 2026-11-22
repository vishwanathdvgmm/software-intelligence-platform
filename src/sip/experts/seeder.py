"""Default expert seeder for PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from sip.core.contracts.experts import Expert, ExpertConfig, ExpertStatus
from sip.infrastructure.database.models import ExpertModel
from sip.infrastructure.database.repositories import PostgresExpertRepository

logger = structlog.get_logger(__name__)

DEFAULT_EXPERTS = [
    {
        "name": "FastAPI Expert",
        "slug": "fastapi-expert",
        "description": "Specialized in FastAPI, Pydantic v2, Starlette, ASGI, and Python async web development.",
        "domains": ["python", "fastapi", "web"],
    },
    {
        "name": "Python 3.12 Expert",
        "slug": "python-expert",
        "description": "Specialized in Python 3.12 modern syntax, standard library, asyncio, and typing.",
        "domains": ["python", "backend"],
    },
    {
        "name": "React 19 Expert",
        "slug": "react-expert",
        "description": "Specialized in React 19, hooks, component architecture, and modern TypeScript frontend.",
        "domains": ["typescript", "react", "frontend"],
    },
    {
        "name": "Docker & Infrastructure Expert",
        "slug": "docker-expert",
        "description": "Specialized in Docker containerization, Docker Compose, multi-stage builds, and deployment.",
        "domains": ["devops", "docker", "containers"],
    },
]


async def seed_default_experts(session: AsyncSession) -> Expert:
    """Seed standard software experts if none exist, returning the primary active expert."""
    repo = PostgresExpertRepository(session)
    active_experts = await repo.list_active()
    if active_experts:
        return active_experts[0]

    all_experts = await repo.list_all()
    if all_experts:
        return all_experts[0]

    logger.info("seeding_default_experts", count=len(DEFAULT_EXPERTS))
    first_expert: Expert | None = None

    for item in DEFAULT_EXPERTS:
        now = datetime.now(UTC)
        name_str = str(item["name"])
        slug_str = str(item["slug"])
        desc_str = str(item["description"])
        expert = Expert(
            id=uuid4(),
            name=name_str,
            slug=slug_str,
            description=desc_str,
            status=ExpertStatus.ACTIVE,
            config=ExpertConfig(
                system_prompt=f"You are a world-class {name_str}. Provide concise, authoritative code and answers.",
                confidence_threshold=0.75,
                max_iterations=10,
                max_tool_calls=20,
            ),
            config_version=1,
            created_at=now,
            updated_at=now,
            activated_at=now,
        )
        await repo.save(expert)
        if first_expert is None:
            first_expert = expert

    await session.commit()
    logger.info("default_experts_seeded_successfully", primary=first_expert.name)  # type: ignore[union-attr]
    return first_expert  # type: ignore[return-value]
