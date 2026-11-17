import json
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from sip.core.contracts.knowledge import IndexState
from sip.infrastructure.retrieval.bm25s_index import BM25SLexicalRetriever

@pytest.fixture
def fake_corpus() -> tuple[list[dict[str, str]], UUID, UUID, UUID]:
    doc_id = uuid4()
    v1_id = uuid4()
    v2_id = uuid4()
    
    # Simulate a corpus where the document has version v1 indexed
    return [
        {
            "knowledge_record_json": json.dumps({
                "document": {"id": str(doc_id)},
                "document_version": {"id": str(v1_id)}
            })
        }
    ], doc_id, v1_id, v2_id

@pytest.mark.asyncio
async def test_bm25s_index_state(tmp_path: Path, fake_corpus: tuple[list[dict[str, str]], UUID, UUID, UUID]) -> None:
    from unittest.mock import patch
    
    # This is a bit hacky to test without full BM25S setup, we mock the corpus
    class FakeBM25S:
        def __init__(self, corpus: list[dict[str, str]]) -> None:
            self.corpus = corpus
    
    corpus, doc_id, v1_id, v2_id = fake_corpus
    
    with patch("bm25s.BM25.load") as mock_load:
        # We mock the retriever loading to bypass actual bm25s indexing
        mock_load.return_value = FakeBM25S(corpus)
        retriever = BM25SLexicalRetriever(tmp_path)
    
    # Current
    state = await retriever.get_document_index_state(doc_id, v1_id)
    assert state == IndexState.CURRENT
    
    # Stale (asking for v2 but v1 is in index)
    state = await retriever.get_document_index_state(doc_id, v2_id)
    assert state == IndexState.STALE
    
    # Missing (asking for an unknown doc)
    state = await retriever.get_document_index_state(uuid4(), v1_id)
    assert state == IndexState.MISSING
    
    # Failed / Empty corpus
    with patch("bm25s.BM25.load") as mock_load:
        mock_load.return_value = FakeBM25S([])
        empty_retriever = BM25SLexicalRetriever(tmp_path)
    state = await empty_retriever.get_document_index_state(doc_id, v1_id)
    assert state == IndexState.MISSING

@pytest.mark.asyncio
async def test_qdrant_index_state(fake_corpus: tuple[list[dict[str, str]], UUID, UUID, UUID]) -> None:
    from sip.infrastructure.retrieval.qdrant import QdrantSemanticRetriever
    
    class FakePoint:
        def __init__(self, payload: dict[str, str]) -> None:
            self.payload = payload
            
    class FakeResults:
        def __init__(self, points: list[FakePoint]) -> None:
            self.points = points
            
    class FakeQdrantClient:
        def __init__(self, corpus: list[dict[str, str]]) -> None:
            self.corpus = corpus
            
        async def query_points(self, *args, **kwargs) -> FakeResults: # type: ignore
            # return points from corpus
            points = []
            for item in self.corpus:
                if "knowledge_record_json" in item:
                    try:
                        record_json = item["knowledge_record_json"]
                        raw_dict = json.loads(record_json)
                        doc_v_id = raw_dict.get("document_version", {}).get("id")
                        points.append(FakePoint(payload={"document_version_id": doc_v_id}))
                    except Exception:
                        pass
            return FakeResults(points=points)
            
    corpus, doc_id, v1_id, v2_id = fake_corpus
    client = FakeQdrantClient(corpus)
    retriever = QdrantSemanticRetriever(client) # type: ignore
    
    # Current
    state = await retriever.get_document_index_state(doc_id, v1_id)
    assert state == IndexState.CURRENT
    
    # Stale
    state = await retriever.get_document_index_state(doc_id, v2_id)
    assert state == IndexState.STALE
    
    # Missing
    empty_client = FakeQdrantClient([])
    empty_retriever = QdrantSemanticRetriever(empty_client) # type: ignore
    state = await empty_retriever.get_document_index_state(doc_id, v1_id)
    assert state == IndexState.MISSING
