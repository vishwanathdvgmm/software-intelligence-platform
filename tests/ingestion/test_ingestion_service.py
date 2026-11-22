"""Tests for Ingestion Service and Production Indexer."""

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sip.infrastructure.database.models import Base
from sip.api.server import app
from sip.core.contracts.knowledge import (
    AuthorityLevel,
    Chunk,
    ChunkType,
    Document,
    DocumentType,
    DocumentVersion,
    Source,
    SourceType,
)
from sip.ingestion.indexer import CompositeProductionIndexer
from sip.ingestion.service import IngestionService
from sip.security.auth import APIKeyAuth, Role


@pytest.mark.asyncio
async def test_composite_production_indexer(tmp_path: Path) -> None:
    knowledge_repo = MagicMock()
    knowledge_repo.chunk.save = AsyncMock()
    knowledge_repo.chunk.get_records_by_chunk_ids = AsyncMock(return_value={})

    qdrant_client = MagicMock()
    qdrant_client.get_collections = AsyncMock(return_value=MagicMock(collections=[]))
    qdrant_client.create_collection = AsyncMock()
    qdrant_client.upsert = AsyncMock()

    bm25s_dir = tmp_path / "bm25s"
    indexer = CompositeProductionIndexer(
        knowledge_repo=knowledge_repo,
        qdrant_client=qdrant_client,
        bm25s_dir=bm25s_dir,
    )

    doc_id = uuid4()
    ver_id = uuid4()
    chunk = Chunk(
        id=uuid4(),
        document_id=doc_id,
        document_version_id=ver_id,
        source_id=uuid4(),
        software_id=uuid4(),
        source_type=SourceType.OFFICIAL_DOCS,
        authority_level=AuthorityLevel.OFFICIAL,
        chunk_type=ChunkType.TEXT,
        text="Test chunk content for FastAPI",
        token_count=6,
        content_hash="a" * 64,
        position_in_section=0,
        position_in_document=0,
    )
    embeddings = [[0.1] * 384]

    await indexer.index([chunk], embeddings)

    # Verified: chunk saved to Postgres
    knowledge_repo.chunk.save.assert_called_once_with(chunk)
    # Verified: points upserted to Qdrant
    qdrant_client.upsert.assert_called_once()


@pytest.mark.asyncio
async def test_ingestion_service_job_lifecycle(tmp_path: Path) -> None:
    session_maker = MagicMock()
    session = AsyncMock()
    session_maker.return_value.__aenter__.return_value = session

    qdrant_client = MagicMock()
    embedding_provider = MagicMock()
    embedding_provider.embed = AsyncMock(return_value=[[0.1] * 384])

    service = IngestionService(
        session_maker=session_maker,
        qdrant_client=qdrant_client,
        embedding_provider=embedding_provider,
        bm25s_dir=tmp_path / "bm25s",
    )

    with patch.object(service, "_execute_job", new_callable=AsyncMock):
        job = service.start_ingestion(
            url="https://fastapi.tiangolo.com",
            software_name="FastAPI",
            version_tag="0.115.0",
        )

        assert job.status == "pending"
        assert job.software_name == "FastAPI"
        assert job.url == "https://fastapi.tiangolo.com"

        retrieved = service.get_job(job.job_id)
        assert retrieved is not None
        assert retrieved.job_id == job.job_id

        jobs = service.list_jobs()
        assert len(jobs) == 1


def test_ingest_api_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_provider = APIKeyAuth()
    auth_provider.register_key("test_api_key_admin", "user_1", Role.ADMIN)
    monkeypatch.setattr("sip.security.middleware.get_auth", lambda: auth_provider)
    headers = {"Authorization": "Bearer test_api_key_admin"}

    client = TestClient(app)

    mock_container = MagicMock()
    mock_ingest_service = MagicMock()
    mock_container.ingestion_service = mock_ingest_service

    job_data = MagicMock(
        job_id="test-job-123",
        status="running",
        url="https://example.com/docs",
        model_dump=lambda mode="json": {
            "job_id": "test-job-123",
            "status": "running",
            "url": "https://example.com/docs",
            "pages_crawled": 5,
        },
    )
    mock_ingest_service.start_ingestion.return_value = job_data
    mock_ingest_service.list_jobs.return_value = [job_data]
    mock_ingest_service.get_job.return_value = job_data

    import sip.api.dependencies

    app.dependency_overrides[sip.api.dependencies.get_container] = lambda: mock_container

    try:
        # 1. Trigger Ingestion
        resp = client.post(
            "/api/ingest",
            json={
                "url": "https://example.com/docs",
                "software_name": "ExampleLib",
                "version_tag": "1.0",
            },
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["job_id"] == "test-job-123"

        # 2. List Jobs
        resp_list = client.get("/api/ingest/jobs", headers=headers)
        assert resp_list.status_code == 200
        assert len(resp_list.json()) == 1

        # 3. Get Job by ID
        resp_get = client.get("/api/ingest/jobs/test-job-123", headers=headers)
        assert resp_get.status_code == 200
        assert resp_get.json()["pages_crawled"] == 5

    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ingest_document_text_direct(tmp_path: Path) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    qdrant_client = MagicMock()
    qdrant_client.get_collections = AsyncMock(return_value=MagicMock(collections=[]))
    qdrant_client.create_collection = AsyncMock()
    qdrant_client.upsert = AsyncMock()

    embedding_provider = MagicMock()
    embedding_provider.embed = AsyncMock(return_value=[[0.05] * 384, [0.02] * 384])

    service = IngestionService(
        session_maker=session_maker,
        qdrant_client=qdrant_client,
        embedding_provider=embedding_provider,
        bm25s_dir=tmp_path / "bm25s",
    )

    result = await service.ingest_document_text(
        title="resume_overview.md",
        content="# Software Engineer Profile\n\nExperienced with Python, FastAPI, Docker, and Qdrant vector databases.",
        software_name="Resume Vault",
    )

    assert result["status"] == "indexed"
    assert result["title"] == "resume_overview.md"
    assert result["chunks_indexed"] >= 1
    assert "document_id" in result

    # Clean up
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

