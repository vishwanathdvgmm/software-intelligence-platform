"""Ingestion Service for managing background crawling and indexing jobs."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import hashlib
from pathlib import Path
import re
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
import structlog

from sip.core.contracts.knowledge import (
    AuthorityLevel,
    Software,
    SoftwareVersion,
    Source,
    SourceType,
)
from sip.core.protocols.retrieval import EmbeddingProvider
from sip.infrastructure.database.repositories import PostgresKnowledgeRepository
from sip.ingestion.chunker import MarkdownChunker
from sip.ingestion.fetcher import HttpxFetcher
from sip.ingestion.frontier import CrawlFrontier
from sip.ingestion.indexer import CompositeProductionIndexer
from sip.ingestion.parser import HtmlParser
from sip.ingestion.pipeline import BasicSourceAdapter

logger = structlog.get_logger(__name__)


def _slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    return re.sub(r"[\s_-]+", "-", text)


class IngestionJob(BaseModel):
    """Metadata and live status of an ingestion task."""

    job_id: str
    url: str
    software_name: str
    version_tag: str
    expert_id: str | None = None
    status: str = "pending"  # "pending", "running", "completed", "failed"
    pages_crawled: int = 0
    chunks_indexed: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    error: str | None = None


class IngestionService:
    """Manages execution and status tracking of documentation ingestion."""

    def __init__(
        self,
        session_maker: async_sessionmaker[AsyncSession],
        qdrant_client: AsyncQdrantClient,
        embedding_provider: EmbeddingProvider,
        bm25s_dir: Path | None = None,
        default_expert_id: UUID | None = None,
    ) -> None:
        self.session_maker = session_maker
        self.qdrant_client = qdrant_client
        self.embedding_provider = embedding_provider
        self.bm25s_dir = bm25s_dir
        self.default_expert_id = default_expert_id
        self._jobs: dict[str, IngestionJob] = {}

    def get_job(self, job_id: str) -> IngestionJob | None:
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[IngestionJob]:
        return list(self._jobs.values())

    def start_ingestion(
        self,
        url: str,
        software_name: str,
        version_tag: str = "latest",
        expert_id: UUID | None = None,
        max_depth: int = 2,
        max_pages: int = 50,
    ) -> IngestionJob:
        """Trigger an asynchronous ingestion job."""
        job_id = str(uuid4())
        job = IngestionJob(
            job_id=job_id,
            url=url,
            software_name=software_name,
            version_tag=version_tag,
            expert_id=str(expert_id) if expert_id else None,
            status="pending",
        )
        self._jobs[job_id] = job

        # Spawn background execution
        asyncio.create_task(
            self._execute_job(
                job=job,
                expert_id=expert_id or self.default_expert_id,
                max_depth=max_depth,
                max_pages=max_pages,
            )
        )
        return job

    async def _execute_job(
        self,
        job: IngestionJob,
        expert_id: UUID | None,
        max_depth: int,
        max_pages: int,
    ) -> None:
        job.status = "running"
        logger.info("ingestion_job_started", job_id=job.job_id, url=job.url)

        try:
            async with self.session_maker() as session:
                knowledge_repo = PostgresKnowledgeRepository(session)

                # 1. Resolve or create Software record
                slug = _slugify(job.software_name)
                software = await knowledge_repo.software.get_by_slug(slug)
                if not software:
                    software = Software(
                        id=uuid4(),
                        name=job.software_name,
                        slug=slug,
                        description=f"{job.software_name} documentation",
                        homepage_url=job.url,
                    )
                    await knowledge_repo.software.save(software)

                # 2. Resolve or create SoftwareVersion
                soft_version = SoftwareVersion(
                    id=uuid4(),
                    software_id=software.id,
                    version_name=job.version_tag,
                    version_string=job.version_tag,
                )
                await knowledge_repo.software.save_version(soft_version)

                # 3. Resolve or create Source
                source = Source(
                    id=uuid4(),
                    software_id=software.id,
                    url=job.url,
                    source_type=SourceType.OFFICIAL_DOCS,
                    authority_level=AuthorityLevel.OFFICIAL,
                    name=f"{job.software_name} Official Documentation",
                    is_active=True,
                )
                await knowledge_repo.source.save(source)
                await session.commit()

                # 4. Assemble Ingestion Components
                frontier = CrawlFrontier(max_depth=max_depth, max_pages=max_pages)
                fetcher = HttpxFetcher()
                parser = HtmlParser()
                chunker = MarkdownChunker()
                indexer = CompositeProductionIndexer(
                    knowledge_repo=knowledge_repo,
                    qdrant_client=self.qdrant_client,
                    bm25s_dir=self.bm25s_dir,
                    default_expert_id=expert_id,
                )

                adapter = BasicSourceAdapter(
                    frontier=frontier,
                    fetcher=fetcher,
                    parser=parser,
                    chunker=chunker,
                    embedder=self.embedding_provider,  # type: ignore[arg-type]
                    indexer=indexer,
                    repository=knowledge_repo,
                )

                # 5. Run Crawler & Ingestion Stream
                async for _doc in adapter.run(source):
                    job.pages_crawled += 1
                    job.chunks_indexed = adapter.total_chunks_indexed
                    await session.commit()

                job.chunks_indexed = adapter.total_chunks_indexed
                job.status = "completed"
                job.completed_at = datetime.now(UTC)
                logger.info(
                    "ingestion_job_completed",
                    job_id=job.job_id,
                    pages_crawled=job.pages_crawled,
                )

        except Exception as e:
            job.status = "failed"
            job.error = str(e)
            job.completed_at = datetime.now(UTC)
            logger.error("ingestion_job_failed", job_id=job.job_id, error=str(e))

    async def ingest_document_text(
        self,
        title: str,
        content: str,
        software_name: str = "User Upload",
        version_tag: str = "latest",
        expert_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Directly chunk, embed, and index text content from an uploaded file."""
        from sip.core.contracts.knowledge import Document, DocumentType, DocumentVersion, SourceType, AuthorityLevel
        from sip.ingestion.extractor import extract_text_from_file

        clean_text, detected_type = extract_text_from_file(title, content)
        raw_bytes_len = len(content.encode("utf-8", errors="replace"))

        async with self.session_maker() as session:
            knowledge_repo = PostgresKnowledgeRepository(session)

            # 1. Resolve or create Software
            slug = _slugify(software_name)
            software = await knowledge_repo.software.get_by_slug(slug)
            if not software:
                software = Software(
                    id=uuid4(),
                    name=software_name,
                    slug=slug,
                    description=f"{software_name} documentation",
                    homepage_url=f"local://{title}",
                )
                await knowledge_repo.software.save(software)

            # 2. Resolve or create SoftwareVersion
            soft_version = SoftwareVersion(
                id=uuid4(),
                software_id=software.id,
                version_name=version_tag,
                version_string=version_tag,
            )
            await knowledge_repo.software.save_version(soft_version)

            # 3. Resolve or create Source
            source = Source(
                id=uuid4(),
                software_id=software.id,
                url=f"file://{title}",
                source_type=SourceType.COMMUNITY_DOCS,
                authority_level=AuthorityLevel.OFFICIAL,
                name=title,
                is_active=True,
            )
            await knowledge_repo.source.save(source)
            await session.commit()

            # 4. Create Document & Version
            doc_id = uuid4()
            doc_type = DocumentType.REFERENCE if detected_type in ("code", "table", "data") else DocumentType.GUIDE
            doc = Document(
                id=doc_id,
                source_id=source.id,
                software_id=software.id,
                url=f"file://{title}",
                document_type=doc_type,
                title=title,
                language="en",
            )
            await knowledge_repo.document.save(doc)

            content_sha256 = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()
            doc_version = DocumentVersion(
                id=uuid4(),
                document_id=doc.id,
                content_hash=content_sha256,
                version_number=1,
                raw_size_bytes=raw_bytes_len,
                is_current=True,
                ingestion_run_id=uuid4(),
            )
            await knowledge_repo.document.save_version(doc_version)
            await session.commit()

            # 5. Chunk the content
            chunker = MarkdownChunker()
            chunks = list(
                chunker.chunk(
                    text=clean_text,
                    document=doc,
                    document_version=doc_version,
                    source=source,
                )
            )

            # 6. Embed & Index
            if chunks:
                texts = [c.text for c in chunks]
                if hasattr(self.embedding_provider, "embed"):
                    embeds = await self.embedding_provider.embed(texts)
                elif hasattr(self.embedding_provider, "embed_documents"):
                    embeds = await self.embedding_provider.embed_documents(texts)
                elif hasattr(self.embedding_provider, "embed_batch"):
                    embeds = await self.embedding_provider.embed_batch(texts)  # type: ignore[attr-defined]
                else:
                    embeds = [[0.0] * 384 for _ in texts]

                indexer = CompositeProductionIndexer(
                    knowledge_repo=knowledge_repo,
                    qdrant_client=self.qdrant_client,
                    bm25s_dir=self.bm25s_dir,
                    default_expert_id=expert_id or self.default_expert_id,
                )
                await indexer.index(chunks=chunks, embeddings=embeds, expert_id=expert_id or self.default_expert_id)
                await session.commit()

            return {
                "document_id": str(doc_id),
                "title": title,
                "chunks_indexed": len(chunks),
                "file_size_bytes": raw_bytes_len,
                "status": "indexed",
            }
