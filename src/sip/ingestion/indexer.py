"""Production Composite Indexer.

Persists Chunks across PostgreSQL, Qdrant (semantic vector search),
and BM25S (lexical search).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID

import bm25s
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as rest
import structlog

from sip.core.contracts.knowledge import Chunk, KnowledgeRecord
from sip.core.protocols.ingestion import Indexer
from sip.infrastructure.database.repositories import PostgresKnowledgeRepository

logger = structlog.get_logger(__name__)


class CompositeProductionIndexer(Indexer):
    """Production Indexer storing to PostgreSQL, Qdrant, and BM25S."""

    def __init__(
        self,
        knowledge_repo: PostgresKnowledgeRepository,
        qdrant_client: AsyncQdrantClient,
        collection_name: str = "sip_knowledge",
        bm25s_dir: Path | None = None,
        default_expert_id: UUID | None = None,
    ) -> None:
        self.knowledge_repo = knowledge_repo
        self.qdrant_client = qdrant_client
        self.collection_name = collection_name
        self.bm25s_dir = bm25s_dir
        self.default_expert_id = default_expert_id
        self._collection_ensured = False

    async def _ensure_collection(self, vector_size: int = 384) -> None:
        if self._collection_ensured:
            return
        try:
            collections = await self.qdrant_client.get_collections()
            collection_names = [c.name for c in collections.collections]
            if self.collection_name not in collection_names:
                await self.qdrant_client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=rest.VectorParams(
                        size=vector_size,
                        distance=rest.Distance.COSINE,
                    ),
                )
                logger.info("qdrant_collection_created", collection=self.collection_name)
            self._collection_ensured = True
        except Exception as e:
            logger.warning("qdrant_collection_check_failed", error=str(e))

    async def index(
        self,
        chunks: list[Chunk],
        embeddings: list[list[float]],
        expert_id: UUID | None = None,
    ) -> None:
        """Persist chunks into PostgreSQL, Qdrant, and BM25S."""
        if not chunks:
            return

        active_expert_id = expert_id or self.default_expert_id
        vector_dim = len(embeddings[0]) if embeddings and embeddings[0] else 384

        # 1. PostgreSQL Chunk Persistence
        for chunk in chunks:
            await self.knowledge_repo.chunk.save(chunk)

        # 2. Qdrant Vector Upsert
        await self._ensure_collection(vector_dim)

        records = await self.knowledge_repo.chunk.get_records_by_chunk_ids(
            [c.id for c in chunks]
        )

        points: list[rest.PointStruct] = []
        for chunk, emb in zip(chunks, embeddings, strict=False):
            rec = records.get(chunk.id)
            rec_json = (
                rec.model_dump_json()
                if rec
                else json.dumps({
                    "chunk": chunk.model_dump(mode="json"),
                    "document": {"id": str(chunk.document_id)},
                    "document_version": {"id": str(chunk.document_version_id)},
                })
            )

            payload: dict[str, Any] = {
                "chunk_id": str(chunk.id),
                "expert_id": str(active_expert_id) if active_expert_id else None,
                "document_id": str(chunk.document_id),
                "text": chunk.text,
                "knowledge_record_json": rec_json,
            }
            points.append(
                rest.PointStruct(
                    id=str(chunk.id),
                    vector=emb,
                    payload=payload,
                )
            )

        try:
            await self.qdrant_client.upsert(
                collection_name=self.collection_name,
                points=points,
            )
            logger.info("qdrant_indexed_chunks", count=len(points))
        except Exception as e:
            logger.error("qdrant_upsert_failed", error=repr(e))

        # 3. BM25S Lexical Indexing
        if self.bm25s_dir:
            self._update_bm25s(chunks, records, active_expert_id)

    def _update_bm25s(
        self,
        chunks: list[Chunk],
        records: dict[UUID, KnowledgeRecord],
        expert_id: UUID | None,
    ) -> None:
        """Update or rebuild BM25S lexical index on disk."""
        if not self.bm25s_dir:
            return
        try:
            self.bm25s_dir.mkdir(parents=True, exist_ok=True)
            existing_corpus: list[dict[str, Any]] = []
            if (self.bm25s_dir / "corpus.jsonl").exists():
                try:
                    retriever = bm25s.BM25.load(str(self.bm25s_dir), load_corpus=True)
                    if hasattr(retriever, "corpus") and retriever.corpus:
                        existing_corpus = list(retriever.corpus)
                except Exception:
                    existing_corpus = []

            for chunk in chunks:
                rec = records.get(chunk.id)
                rec_json = (
                    rec.model_dump_json()
                    if rec
                    else json.dumps({
                        "chunk": chunk.model_dump(mode="json"),
                        "document": {"id": str(chunk.document_id)},
                        "document_version": {"id": str(chunk.document_version_id)},
                    })
                )
                existing_corpus.append({
                    "text": chunk.text,
                    "knowledge_record_json": rec_json,
                    "expert_id": str(expert_id) if expert_id else None,
                })

            new_retriever = bm25s.BM25(corpus=existing_corpus)
            corpus_texts = [item["text"] for item in existing_corpus]
            new_retriever.index(bm25s.tokenize(corpus_texts))
            new_retriever.save(str(self.bm25s_dir))
            logger.info("bm25s_indexed_chunks", total_corpus=len(existing_corpus))
        except Exception as e:
            logger.warning("bm25s_index_failed", error=str(e))
