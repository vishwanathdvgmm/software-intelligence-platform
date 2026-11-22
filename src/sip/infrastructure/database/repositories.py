"""PostgreSQL implementations of the repository protocols."""

from typing import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from sip.core.contracts.experts import Expert, ExpertConfig, ExpertStatus, ExpertVersion
from sip.infrastructure.database.models import (
    ExpertModel, ExpertVersionModel,
    SoftwareModel, SoftwareVersionModel,
    SourceModel, DocumentModel, DocumentVersionModel, ChunkModel
)
from sip.core.contracts.knowledge import (
    Software, SoftwareVersion, Source, Document, DocumentVersion, Chunk, KnowledgeRecord,
    SourceType, AuthorityLevel, ChunkType, DocumentType
)

class PostgresExpertRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, expert_id: UUID) -> Expert | None:
        stmt = select(ExpertModel).where(ExpertModel.id == expert_id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if not model:
            return None
        return self._to_entity(model)

    async def save(self, expert: Expert) -> None:
        stmt = select(ExpertModel).where(ExpertModel.id == expert.id)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        
        if not model:
            model = ExpertModel(
                id=expert.id,
                name=expert.name,
                slug=expert.slug,
                description=expert.description,
                status=expert.status.value,
                config=expert.config.model_dump(mode="json"),
                config_version=expert.config_version,
                created_at=expert.created_at,
                updated_at=expert.updated_at,
                activated_at=expert.activated_at,
            )
            self._session.add(model)
        else:
            model.name = expert.name
            model.slug = expert.slug
            model.description = expert.description
            model.status = expert.status.value
            model.config = expert.config.model_dump(mode="json")
            model.config_version = expert.config_version
            model.updated_at = expert.updated_at
            model.activated_at = expert.activated_at
        
        await self._session.flush()

    async def get_by_slug(self, slug: str) -> Expert | None:
        stmt = select(ExpertModel).where(ExpertModel.slug == slug)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if not model:
            return None
        return self._to_entity(model)

    async def list_active(self) -> list[Expert]:
        stmt = select(ExpertModel).where(ExpertModel.status == ExpertStatus.ACTIVE.value)
        result = await self._session.execute(stmt)
        return [self._to_entity(m) for m in result.scalars().all()]

    async def list_all(self) -> list[Expert]:
        stmt = select(ExpertModel).order_by(ExpertModel.created_at.desc())
        result = await self._session.execute(stmt)
        return [self._to_entity(m) for m in result.scalars().all()]

    def _to_entity(self, model: ExpertModel) -> Expert:
        return Expert(
            id=model.id,
            name=model.name,
            slug=model.slug,
            description=model.description,
            status=ExpertStatus(model.status),
            config=ExpertConfig.model_validate(model.config),
            config_version=model.config_version,
            created_at=model.created_at,
            updated_at=model.updated_at,
            activated_at=model.activated_at,
        )

class PostgresExpertVersionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, version: ExpertVersion) -> None:
        model = ExpertVersionModel(
            id=version.id,
            expert_id=version.expert_id,
            version_number=version.version_number,
            config_snapshot=version.config_snapshot.model_dump(mode="json"),
            change_reason=version.change_reason,
            created_at=version.created_at,
            created_by=version.created_by,
        )
        self._session.add(model)
        await self._session.flush()

    async def get_latest(self, expert_id: UUID) -> ExpertVersion | None:
        stmt = (
            select(ExpertVersionModel)
            .where(ExpertVersionModel.expert_id == expert_id)
            .order_by(ExpertVersionModel.version_number.desc())
            .limit(1)
        )
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        if not model:
            return None
        return self._to_entity(model)

    async def list_by_expert(self, expert_id: UUID) -> list[ExpertVersion]:
        stmt = (
            select(ExpertVersionModel)
            .where(ExpertVersionModel.expert_id == expert_id)
            .order_by(ExpertVersionModel.version_number.desc())
        )
        result = await self._session.execute(stmt)
        return [self._to_entity(m) for m in result.scalars().all()]

    def _to_entity(self, model: ExpertVersionModel) -> ExpertVersion:
        return ExpertVersion(
            id=model.id,
            expert_id=model.expert_id,
            version_number=model.version_number,
            config_snapshot=ExpertConfig.model_validate(model.config_snapshot),
            change_reason=model.change_reason,
            created_at=model.created_at,
            created_by=model.created_by,
        )

class PostgresSoftwareRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, software_id: UUID) -> Software | None:
        model = await self._session.get(SoftwareModel, software_id)
        return self._to_software(model) if model else None

    async def get_by_slug(self, slug: str) -> Software | None:
        stmt = select(SoftwareModel).where(SoftwareModel.slug == slug)
        result = await self._session.execute(stmt)
        model = result.scalar_one_or_none()
        return self._to_software(model) if model else None

    async def save(self, software: Software) -> None:
        model = await self._session.get(SoftwareModel, software.id)
        if not model:
            model = SoftwareModel(id=software.id, name=software.name, slug=software.slug, description=software.description, homepage_url=software.homepage_url)
            self._session.add(model)
        else:
            model.name = software.name
            model.slug = software.slug
            model.description = software.description
            model.homepage_url = software.homepage_url
        await self._session.flush()

    async def get_version(self, version_id: UUID) -> SoftwareVersion | None:
        model = await self._session.get(SoftwareVersionModel, version_id)
        return self._to_software_version(model) if model else None

    async def save_version(self, version: SoftwareVersion) -> None:
        model = await self._session.get(SoftwareVersionModel, version.id)
        if not model:
            model = SoftwareVersionModel(
                id=version.id, software_id=version.software_id, version_string=version.version_string,
                major=version.major, minor=version.minor, patch=version.patch,
                is_latest=version.is_latest, release_date=version.release_date
            )
            self._session.add(model)
        else:
            model.version_string = version.version_string
            model.major = version.major
            model.minor = version.minor
            model.patch = version.patch
            model.is_latest = version.is_latest
            model.release_date = version.release_date
        await self._session.flush()

    def _to_software(self, m: SoftwareModel) -> Software:
        return Software(id=m.id, name=m.name, slug=m.slug, description=m.description, homepage_url=m.homepage_url)

    def _to_software_version(self, m: SoftwareVersionModel) -> SoftwareVersion:
        return SoftwareVersion(id=m.id, software_id=m.software_id, version_string=m.version_string, major=m.major, minor=m.minor, patch=m.patch, is_latest=m.is_latest, release_date=m.release_date)

class PostgresSourceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, source_id: UUID) -> Source | None:
        model = await self._session.get(SourceModel, source_id)
        return self._to_source(model) if model else None

    async def save(self, source: Source) -> None:
        model = await self._session.get(SourceModel, source.id)
        if not model:
            model = SourceModel(
                id=source.id, software_id=source.software_id, url=source.url, source_type=source.source_type,
                authority_level=source.authority_level, name=source.name, is_active=source.is_active,
                crawl_frequency_hours=source.crawl_frequency_hours
            )
            self._session.add(model)
        else:
            model.url = source.url
            model.source_type = source.source_type
            model.authority_level = source.authority_level
            model.name = source.name
            model.is_active = source.is_active
            model.crawl_frequency_hours = source.crawl_frequency_hours
        await self._session.flush()
        
    def _to_source(self, m: SourceModel) -> Source:
        return Source(id=m.id, software_id=m.software_id, url=m.url, source_type=m.source_type, authority_level=m.authority_level, name=m.name, is_active=m.is_active, crawl_frequency_hours=m.crawl_frequency_hours)

class PostgresDocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, document_id: UUID) -> Document | None:
        model = await self._session.get(DocumentModel, document_id)
        return self._to_doc(model) if model else None

    async def get_by_url(self, url: str) -> Document | None:
        stmt = select(DocumentModel).where(DocumentModel.url == url)
        res = await self._session.execute(stmt)
        model = res.scalar_one_or_none()
        return self._to_doc(model) if model else None

    async def save(self, document: Document) -> None:
        model = await self._session.get(DocumentModel, document.id)
        if not model:
            model = DocumentModel(id=document.id, source_id=document.source_id, software_id=document.software_id, url=document.url, document_type=document.document_type, title=document.title, language=document.language)
            self._session.add(model)
        else:
            model.title = document.title
            model.document_type = document.document_type
        await self._session.flush()

    async def get_version(self, version_id: UUID) -> DocumentVersion | None:
        model = await self._session.get(DocumentVersionModel, version_id)
        return self._to_doc_version(model) if model else None

    async def get_latest_version(self, document_id: UUID) -> DocumentVersion | None:
        stmt = select(DocumentVersionModel).where(
            DocumentVersionModel.document_id == document_id,
            DocumentVersionModel.is_current == True
        )
        res = await self._session.execute(stmt)
        model = res.scalar_one_or_none()
        return self._to_doc_version(model) if model else None

    async def save_version(self, version: DocumentVersion) -> None:
        model = await self._session.get(DocumentVersionModel, version.id)
        if not model:
            model = DocumentVersionModel(id=version.id, document_id=version.document_id, content_hash=version.content_hash, version_number=version.version_number, raw_size_bytes=version.raw_size_bytes, is_current=version.is_current, ingestion_run_id=version.ingestion_run_id)
            self._session.add(model)
        else:
            model.is_current = version.is_current
        await self._session.flush()

    def _to_doc(self, m: DocumentModel) -> Document:
        return Document(id=m.id, source_id=m.source_id, software_id=m.software_id, url=m.url, document_type=m.document_type, title=m.title, language=m.language)

    def _to_doc_version(self, m: DocumentVersionModel) -> DocumentVersion:
        return DocumentVersion(id=m.id, document_id=m.document_id, content_hash=m.content_hash, version_number=m.version_number, raw_size_bytes=m.raw_size_bytes, is_current=m.is_current, ingestion_run_id=m.ingestion_run_id)

class PostgresChunkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, chunk_id: UUID) -> Chunk | None:
        model = await self._session.get(ChunkModel, chunk_id)
        return self._to_chunk(model) if model else None

    async def save(self, chunk: Chunk) -> None:
        model = await self._session.get(ChunkModel, chunk.id)
        if not model:
            model = ChunkModel(
                id=chunk.id, document_version_id=chunk.document_version_id, document_id=chunk.document_id,
                section_id=chunk.section_id, software_id=chunk.software_id, source_id=chunk.source_id,
                source_type=chunk.source_type, authority_level=chunk.authority_level, text=chunk.text,
                chunk_type=chunk.chunk_type, content_hash=chunk.content_hash, position_in_section=chunk.position_in_section,
                position_in_document=chunk.position_in_document
            )
            self._session.add(model)
        await self._session.flush()

    async def get_by_ids(self, chunk_ids: list[UUID]) -> dict[UUID, Chunk]:
        stmt = select(ChunkModel).where(ChunkModel.id.in_(chunk_ids))
        res = await self._session.execute(stmt)
        return {m.id: self._to_chunk(m) for m in res.scalars().all()}

    async def get_records_by_chunk_ids(self, chunk_ids: list[UUID]) -> dict[UUID, KnowledgeRecord]:
        stmt = (
            select(ChunkModel)
            .options(
                selectinload(ChunkModel.document_version).selectinload(DocumentVersionModel.document).selectinload(DocumentModel.source).selectinload(SourceModel.software)
            )
            .where(ChunkModel.id.in_(chunk_ids))
        )
        res = await self._session.execute(stmt)
        records = {}
        for m in res.scalars().all():
            dv = m.document_version
            doc = dv.document
            src = doc.source
            sw = src.software
            
            chunk = self._to_chunk(m)
            records[chunk.id] = KnowledgeRecord(
                chunk=chunk,
                document=Document(id=doc.id, source_id=doc.source_id, software_id=doc.software_id, url=doc.url, document_type=doc.document_type, title=doc.title, language=doc.language),
                document_version=DocumentVersion(id=dv.id, document_id=dv.document_id, content_hash=dv.content_hash, version_number=dv.version_number, raw_size_bytes=dv.raw_size_bytes, is_current=dv.is_current, ingestion_run_id=dv.ingestion_run_id),
                source=Source(id=src.id, software_id=src.software_id, url=src.url, source_type=src.source_type, authority_level=src.authority_level, name=src.name, is_active=src.is_active, crawl_frequency_hours=src.crawl_frequency_hours),
                software=Software(id=sw.id, name=sw.name, slug=sw.slug, description=sw.description, homepage_url=sw.homepage_url)
            )
        return records

    def _to_chunk(self, m: ChunkModel) -> Chunk:
        return Chunk(
            id=m.id, document_version_id=m.document_version_id, document_id=m.document_id, section_id=m.section_id,
            software_id=m.software_id, source_id=m.source_id, source_type=m.source_type, authority_level=m.authority_level,
            text=m.text, chunk_type=m.chunk_type, content_hash=m.content_hash, position_in_section=m.position_in_section,
            position_in_document=m.position_in_document
        )

class PostgresKnowledgeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.software = PostgresSoftwareRepository(session)
        self.source = PostgresSourceRepository(session)
        self.document = PostgresDocumentRepository(session)
        self.chunk = PostgresChunkRepository(session)
    
    async def save_record(self, record: KnowledgeRecord) -> None:
        await self.software.save(record.software)
        if record.software_version:
            await self.software.save_version(record.software_version)
        await self.source.save(record.source)
        await self.document.save(record.document)
        await self.document.save_version(record.document_version)
        await self.chunk.save(record.chunk)
