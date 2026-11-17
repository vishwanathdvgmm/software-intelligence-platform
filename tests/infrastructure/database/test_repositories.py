import pytest
from uuid import uuid4
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sip.infrastructure.database.models import Base
from sip.infrastructure.database.repositories import PostgresSoftwareRepository, PostgresSourceRepository, PostgresDocumentRepository, PostgresChunkRepository
from sip.core.contracts.knowledge import Software, Source, Document, Chunk, SourceType, AuthorityLevel, DocumentType, ChunkType

from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession

@pytest.fixture
async def async_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

@pytest.mark.asyncio
async def test_software_repository(async_session: AsyncSession) -> None:
    repo = PostgresSoftwareRepository(async_session)
    software = Software(id=uuid4(), name="Test Software", slug="test-software")
    
    await repo.save(software)
    
    loaded = await repo.get(software.id)
    assert loaded is not None
    assert loaded.name == "Test Software"
    assert loaded.slug == "test-software"

@pytest.mark.asyncio
async def test_source_repository(async_session: AsyncSession) -> None:
    sw_repo = PostgresSoftwareRepository(async_session)
    repo = PostgresSourceRepository(async_session)
    
    sw = Software(id=uuid4(), name="Test Software", slug="test-software")
    await sw_repo.save(sw)
    
    src = Source(id=uuid4(), software_id=sw.id, url="http://test.com", source_type=SourceType.OFFICIAL_DOCS)
    await repo.save(src)
    
    loaded = await repo.get(src.id)
    assert loaded is not None
    assert loaded.url == "http://test.com"

@pytest.mark.asyncio
async def test_document_repository(async_session: AsyncSession) -> None:
    sw_repo = PostgresSoftwareRepository(async_session)
    src_repo = PostgresSourceRepository(async_session)
    repo = PostgresDocumentRepository(async_session)
    
    sw = Software(id=uuid4(), name="Test Software", slug="test-software")
    await sw_repo.save(sw)
    
    src = Source(id=uuid4(), software_id=sw.id, url="http://test.com", source_type=SourceType.OFFICIAL_DOCS)
    await src_repo.save(src)
    
    doc = Document(id=uuid4(), source_id=src.id, software_id=sw.id, url="http://test.com/doc", document_type=DocumentType.OTHER, title="Test Doc")
    await repo.save(doc)
    
    loaded = await repo.get(doc.id)
    assert loaded is not None
    assert loaded.title == "Test Doc"
