"""Tests for Cross-Encoder Reranker."""

from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from sip.core.contracts.knowledge import (
    AuthorityLevel,
    Chunk,
    ChunkType,
    Document,
    DocumentType,
    DocumentVersion,
    KnowledgeRecord,
    Software,
    SoftwareVersion,
    Source,
    SourceType,
)
from sip.core.contracts.rag import (
    Query,
    RetrievalCandidate,
    RetrievalPlan,
    RetrievalResult,
    RetrievalStrategy,
    RetrievalVersionSnapshot,
)
from sip.core.engine.reranker import MockCrossEncoderReranker, SentenceTransformersCrossEncoderReranker


def _make_candidate(text: str, score: float, rank: int) -> RetrievalCandidate:
    doc_id = uuid4()
    doc_ver_id = uuid4()
    soft_id = uuid4()
    src_id = uuid4()
    chunk_id = uuid4()

    doc = Document(
        software_id=soft_id,
        source_id=src_id,
        document_type=DocumentType.GUIDE,
        url="https://fastapi.tiangolo.com",
    )  # type: ignore
    doc_v = DocumentVersion(
        document_id=doc_id,
        content_hash="a" * 64,
        version_number=1,
    )
    kr = KnowledgeRecord(
        software=Software(slug="fastapi", name="FastAPI", description="FastAPI framework"),
        software_version=SoftwareVersion(software_id=soft_id, version_name="0.115.0", version_string="0.115.0"),
        source=Source(software_id=soft_id, source_type=SourceType.OFFICIAL_DOCS, url="https://fastapi.tiangolo.com", uri="https://fastapi.tiangolo.com"),  # type: ignore
        document=doc,
        document_version=doc_v,
        chunk=Chunk(
            source_id=src_id,
            chunk_type=ChunkType.TEXT,
            text=text,
            token_count=len(text.split()),
            document_id=doc_id,
            document_version_id=doc_ver_id,
            software_id=soft_id,
            source_type=SourceType.OFFICIAL_DOCS,
            authority_level=AuthorityLevel.OFFICIAL,
            content_hash="a" * 64,
            position_in_section=1,
            position_in_document=1,
        ),
    )
    return RetrievalCandidate(
        chunk_id=chunk_id,
        knowledge_record=kr,
        score=score,
        retriever="semantic",
        rank=rank,
    )


def _make_plan() -> RetrievalPlan:
    snapshot = RetrievalVersionSnapshot(
        expert_id=uuid4(),
        expert_version="1.0",
        embedding_model="all-MiniLM-L6-v2",
        embedding_model_version="1",
        embedding_dimension=384,
        reranker_model="cross-encoder/ms-marco-MiniLM-L-6-v2",
        reranker_model_version="1",
        semantic_top_k=5,
        lexical_top_k=5,
        rerank_top_k=2,
        strategy=RetrievalStrategy.HYBRID,
    )
    return RetrievalPlan(
        query_id=uuid4(),
        strategy=RetrievalStrategy.HYBRID,
        semantic_top_k=5,
        lexical_top_k=5,
        rerank_top_k=2,
        version_snapshot=snapshot,
    )


@pytest.mark.asyncio
async def test_reranker_empty_candidates() -> None:
    reranker = SentenceTransformersCrossEncoderReranker()
    query = Query(id=uuid4(), text="How to do async in FastAPI?", expert_id=uuid4())
    plan = _make_plan()
    result = RetrievalResult(query_id=query.id, candidates=())

    evidence = await reranker.rerank(query, result, plan)
    assert evidence == []


@pytest.mark.asyncio
async def test_reranker_scoring_and_ranking() -> None:
    reranker = SentenceTransformersCrossEncoderReranker()
    query = Query(id=uuid4(), text="FastAPI dependency injection", expert_id=uuid4())
    plan = _make_plan()

    cand1 = _make_candidate("Irrelevant text about cooking recipes", score=0.9, rank=1)
    cand2 = _make_candidate("FastAPI Depends allows dependency injection", score=0.7, rank=2)
    cand3 = _make_candidate("Another chunk about dependencies", score=0.6, rank=3)

    result = RetrievalResult(
        query_id=query.id,
        candidates=(cand1, cand2, cand3),
    )

    mock_model = MagicMock()
    # cand2 gets highest score (8.5), cand3 gets 5.0, cand1 gets -2.0
    mock_model.predict.return_value = [-2.0, 8.5, 5.0]

    with patch.object(reranker, "_ensure_model", return_value=mock_model):
        evidence = await reranker.rerank(query, result, plan)

    assert len(evidence) == 2
    assert evidence[0].chunk_id == cand2.chunk_id
    assert evidence[0].rank == 1
    assert evidence[0].reranker_score == 8.5
    assert evidence[1].chunk_id == cand3.chunk_id
    assert evidence[1].rank == 2
    assert evidence[1].reranker_score == 5.0


@pytest.mark.asyncio
async def test_reranker_fallback_on_model_failure() -> None:
    reranker = SentenceTransformersCrossEncoderReranker()
    query = Query(id=uuid4(), text="Query text", expert_id=uuid4())
    plan = _make_plan()

    cand1 = _make_candidate("Chunk 1", score=0.8, rank=1)
    cand2 = _make_candidate("Chunk 2", score=0.5, rank=2)
    result = RetrievalResult(query_id=query.id, candidates=(cand1, cand2))

    with patch.object(reranker, "_ensure_model", return_value=None):
        evidence = await reranker.rerank(query, result, plan)

    assert len(evidence) == 2
    assert evidence[0].chunk_id == cand1.chunk_id
    assert evidence[1].chunk_id == cand2.chunk_id
