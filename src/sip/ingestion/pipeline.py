"""Ingestion Pipeline orchestration."""

import asyncio
import hashlib
import logging
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

from sip.core.contracts import Chunk, Document, DocumentType, DocumentVersion, Source
from sip.core.errors import IngestionError
from sip.core.protocols.ingestion import (
    Chunker,
    Embedder,
    Fetcher,
    Indexer,
    Parser,
    SourceAdapter,
)
from sip.core.protocols.repositories import KnowledgeRepository
from sip.ingestion.frontier import CrawlCandidate, CrawlFrontier

logger = logging.getLogger(__name__)

class BasicSourceAdapter(SourceAdapter):
    """Source adapter that acquires content and enforces bounded scheduling."""

    def __init__(
        self,
        frontier: CrawlFrontier,
        fetcher: Fetcher,
        parser: Parser,
        chunker: Chunker,
        embedder: Embedder,
        indexer: Indexer,
        repository: KnowledgeRepository,
    ) -> None:
        self.frontier = frontier
        self.fetcher = fetcher
        self.parser = parser
        self.chunker = chunker
        self.embedder = embedder
        self.indexer = indexer
        self.repository = repository
        self._document_by_url: dict[str, Document] = {}
        self.total_chunks_indexed: int = 0

    async def run(self, source: Source) -> AsyncGenerator[Document, None]:
        """Crawl the source starting from its root URL."""
        logger.info(f"Starting crawl for {source.url}")
        
        self.frontier.enqueue(CrawlCandidate(url=source.url, depth=0))
        
        while not self.frontier.is_empty():
            candidate = self.frontier.pop()
            if not candidate:
                break
                
            try:
                # 1. Fetch
                artifact = await self.fetcher.fetch(candidate.url)
                
                # 2. Parse and Normalize
                content = await self.parser.parse(artifact)
                content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
                
                # 3. Document Identity
                doc = await self._get_or_create_document(source, candidate.url)
                
                # Check for existing unchanged version
                latest_version = await self.repository.document.get_latest_version(doc.id)
                if latest_version and latest_version.content_hash == content_hash:
                    logger.info(f"Content unchanged for {candidate.url}. Skipping chunking and indexing.")
                    yield doc
                    continue
                
                # New version
                version_number = (latest_version.version_number + 1) if latest_version else 1
                doc_version = DocumentVersion(
                    id=uuid4(),
                    document_id=doc.id,
                    content_hash=content_hash,
                    version_number=version_number,
                    fetched_at=datetime.now(UTC),
                )
                await self.repository.document.save_version(doc_version)
                
                # 4. Chunking
                chunks = self.chunker.chunk(content, doc_version, doc, source)
                
                if not chunks:
                    logger.warning(f"No chunks generated for {candidate.url}")
                    continue
                
                # 5. Embedding
                texts = [chunk.text for chunk in chunks]
                embeddings = await self.embedder.embed(texts)
                
                # 6. Index & Persist
                await self.indexer.index(chunks, embeddings)
                self.total_chunks_indexed += len(chunks)
                
                logger.info(f"Indexed {len(chunks)} chunks for {candidate.url} (version {version_number})")
                yield doc
                
            except Exception as e:
                logger.error(f"Failed to ingest {candidate.url}: {e}", exc_info=True)
                continue

    async def _get_or_create_document(self, source: Source, url: str) -> Document:
        """Get existing document identity from repository or create new one with deterministic UUID."""
        if url in self._document_by_url:
            return self._document_by_url[url]
            
        doc = await self.repository.document.get_by_url(url)
        if not doc:
            doc_id = uuid5(NAMESPACE_URL, url)
            doc = Document(
                id=doc_id,
                source_id=source.id,
                software_id=source.software_id,
                url=url,
                document_type=DocumentType.OTHER,
                title=f"Page {url}",
                language="en",
                created_at=datetime.now(UTC),
            )
            await self.repository.document.save(doc)
            
        self._document_by_url[url] = doc
        return doc
