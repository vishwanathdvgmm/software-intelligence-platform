import pytest
from pathlib import Path
from uuid import uuid4
from sip.infrastructure.retrieval.bm25s_index import BM25SLexicalRetriever
from sip.core.contracts.knowledge import KnowledgeRecord, Chunk, Document, DocumentVersion, Source, Software

def test_bm25s_index(tmp_path: Path) -> None:
    import bm25s
    
    # Create dummy corpus
    records = []
    texts = []
    
    for i in range(3):
        from sip.core.contracts.knowledge import SourceType, AuthorityLevel
        chunk = Chunk(id=uuid4(), document_version_id=uuid4(), document_id=uuid4(), software_id=uuid4(), source_id=uuid4(), source_type=SourceType.OFFICIAL_DOCS, authority_level=AuthorityLevel.OFFICIAL, text=f"keyword{i} test data", position_in_section=0, position_in_document=0, content_hash="a"*64)
        doc = Document(id=uuid4(), source_id=uuid4(), software_id=uuid4(), url="test", title="doc")
        dv = DocumentVersion(id=uuid4(), document_id=uuid4(), content_hash="1"*64, version_number=1)
        src = Source(id=uuid4(), software_id=uuid4(), url="src", source_type=SourceType.OFFICIAL_DOCS)
        sw = Software(id=uuid4(), name="sw", slug="sw")
        
        kr = KnowledgeRecord(chunk=chunk, document=doc, document_version=dv, source=src, software=sw)
        # Store as dict in corpus
        records.append({"knowledge_record_json": kr.model_dump_json()})
        texts.append(chunk.text)
        
    retriever = bm25s.BM25()
    corpus_tokens = bm25s.tokenize(texts)
    retriever.index(corpus_tokens)
    # Using bm25s 0.3.x signature, 'corpus' argument might be passed to index or attached directly.
    # We will attach it directly.
    retriever.corpus = records
    
    retriever.save(str(tmp_path), corpus=records)
    
    lexical = BM25SLexicalRetriever(tmp_path)
    
    # Run async search using pytest-asyncio (or wrap in asyncio.run)
    import asyncio
    results = asyncio.run(lexical.search("keyword0", uuid4(), {}, 10))
    
    assert len(results) > 0
    record, score = results[0]
    assert "keyword0" in record.chunk.text
