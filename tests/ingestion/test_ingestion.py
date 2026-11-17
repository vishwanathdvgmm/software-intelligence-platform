import pytest
import httpx
import hashlib
from datetime import datetime, UTC
from uuid import uuid4, UUID

from sip.ingestion.frontier import CrawlFrontier, CrawlCandidate
from sip.ingestion.parser import HtmlParser
from sip.ingestion.chunker import MarkdownChunker
from sip.ingestion.fetcher import HttpxFetcher, HttpArtifact
from sip.ingestion.pipeline import BasicSourceAdapter
from sip.core.contracts import Document, DocumentVersion, Source, Software, Chunk, KnowledgeRecord
from sip.core.protocols.ingestion import RawArtifact, Fetcher, Parser, Chunker, Embedder, Indexer
from sip.core.protocols.repositories import KnowledgeRepository, DocumentRepository
from sip.core.errors import FetchError

class MockArtifact(RawArtifact):
    def __init__(self, content: bytes, content_type: str = "text/html") -> None:
        self.url = "https://example.com"
        self.content = content
        self.content_type = content_type
        self.status_code = 200

def test_crawl_frontier() -> None:
    frontier = CrawlFrontier(max_depth=2, max_pages=3)
    
    # Enqueue should work
    assert frontier.enqueue(CrawlCandidate("https://example.com/1", depth=0)) == True
    
    # Deduplication
    assert frontier.enqueue(CrawlCandidate("https://example.com/1", depth=0)) == False
    
    # Depth limit
    assert frontier.enqueue(CrawlCandidate("https://example.com/2", depth=3)) == False
    
    # Max pages limit
    assert frontier.enqueue(CrawlCandidate("https://example.com/2", depth=1)) == True
    assert frontier.enqueue(CrawlCandidate("https://example.com/3", depth=1)) == True
    assert frontier.enqueue(CrawlCandidate("https://example.com/4", depth=1)) == True
    
    # Pop items
    item1 = frontier.pop()
    assert item1 is not None and item1.url == "https://example.com/1"
    
    item2 = frontier.pop()
    assert item2 is not None and item2.url == "https://example.com/2"
    
    item3 = frontier.pop()
    assert item3 is not None and item3.url == "https://example.com/3"
    
    # Fourth pop should return None because max_pages=3
    assert frontier.pop() is None

@pytest.mark.asyncio
async def test_html_parser() -> None:
    parser = HtmlParser()
    
    html = b"<html><head><title>Test</title></head><body><h1>Heading</h1><p>Some text</p><script>alert(1)</script></body></html>"
    artifact = MockArtifact(html)
    
    text = await parser.parse(artifact)
    assert "Heading" in text
    assert "Some text" in text
    assert "alert(1)" not in text

def test_markdown_chunker() -> None:
    chunker = MarkdownChunker(max_chunk_size=50)
    
    text = "Paragraph 1 is here.\n\nParagraph 2 is slightly longer and might be chunked separately."
    
    doc = Document(id=uuid4(), source_id=uuid4(), software_id=uuid4(), url="test", title="test", document_type="other", language="en")
    source = Source(id=doc.source_id, software_id=doc.software_id, url="test", name="test", source_type="other", authority_level="official")
    content_hash = hashlib.sha256(b"hash").hexdigest()
    doc_version = DocumentVersion(id=uuid4(), document_id=doc.id, content_hash=content_hash, version_number=1, fetched_at=datetime.now(UTC))
    
    chunks = chunker.chunk(text, doc_version, doc, source)
    
    assert len(chunks) == 2
    assert "Paragraph 1" in chunks[0].text
    assert "Paragraph 2" in chunks[1].text
    
    # Check deterministic ID
    chunks2 = chunker.chunk(text, doc_version, doc, source)
    assert chunks[0].id == chunks2[0].id


class MockFetcher(Fetcher):
    async def fetch(self, url: str) -> RawArtifact:
        return MockArtifact(b"<h1>Title</h1><p>Test</p>")
    async def close(self) -> None:
        pass

class MockEmbedder(Embedder):
    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 768 for _ in texts]

class MockIndexer(Indexer):
    def __init__(self) -> None:
        self.indexed_chunks = 0
    async def index(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        self.indexed_chunks += len(chunks)

class MockDocumentRepo(DocumentRepository):
    def __init__(self) -> None:
        self.docs: dict[str, Document] = {}
        self.versions: dict[str, DocumentVersion] = {}
        
    async def get(self, document_id: UUID) -> Document | None:
        for doc in self.docs.values():
            if str(doc.id) == str(document_id):
                return doc
        return None
        
    async def get_by_url(self, url: str) -> Document | None:
        return self.docs.get(url)
        
    async def save(self, document: Document) -> None:
        self.docs[document.url] = document
        
    async def get_version(self, version_id: UUID) -> DocumentVersion | None:
        return None
        
    async def get_latest_version(self, document_id: UUID) -> DocumentVersion | None:
        return self.versions.get(str(document_id))
        
    async def save_version(self, version: DocumentVersion) -> None:
        self.versions[str(version.document_id)] = version

class MockKnowledgeRepo(KnowledgeRepository):
    def __init__(self) -> None:
        self._doc_repo = MockDocumentRepo()
        
    @property
    def document(self) -> DocumentRepository:
        return self._doc_repo
        
    async def save_record(self, record: KnowledgeRecord) -> None:
        pass

@pytest.mark.asyncio
async def test_pipeline_idempotency() -> None:
    frontier = CrawlFrontier()
    fetcher = MockFetcher()
    parser = HtmlParser()
    chunker = MarkdownChunker()
    embedder = MockEmbedder()
    indexer = MockIndexer()
    repo = MockKnowledgeRepo()
    
    adapter = BasicSourceAdapter(frontier, fetcher, parser, chunker, embedder, indexer, repo)
    
    source = Source(id=uuid4(), software_id=uuid4(), url="https://example.com/test", name="test", source_type="other", authority_level="official")
    
    # Run first time
    docs1 = []
    async for doc in adapter.run(source):
        docs1.append(doc)
    
    assert len(docs1) == 1
    assert indexer.indexed_chunks > 0
    initial_chunks = indexer.indexed_chunks
    
    # Reset frontier for second run
    frontier.visited_urls.clear()
    frontier.page_count = 0
    
    # Run second time - should skip indexing because content hash is unchanged
    docs2 = []
    async for doc in adapter.run(source):
        docs2.append(doc)
        
    assert len(docs2) == 1
    assert indexer.indexed_chunks == initial_chunks  # No new chunks indexed
    assert docs1[0].id == docs2[0].id  # Identity preserved
