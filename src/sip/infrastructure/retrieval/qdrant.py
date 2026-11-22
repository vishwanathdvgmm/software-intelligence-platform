"""Qdrant implementation of the SemanticRetriever protocol."""

from uuid import UUID

from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as rest

from sip.core.contracts.knowledge import KnowledgeRecord, IndexState
from sip.core.protocols.retrieval import SemanticRetriever, EmbeddingProvider

class QdrantSemanticRetriever(SemanticRetriever):
    """Retrieves semantic chunks from Qdrant.

    Assumes that the full KnowledgeRecord is stored as a serialized JSON
    in the payload field `knowledge_record_json`, allowing fast,
    storage-agnostic retrieval without requiring a PostgreSQL join.
    """

    def __init__(
        self,
        client: AsyncQdrantClient,
        collection_name: str = "sip_knowledge",
    ) -> None:
        """Initialize the Qdrant retriever.

        Args:
            client: An AsyncQdrantClient instance.
            collection_name: The name of the Qdrant collection.
        """
        self._client = client
        self._collection_name = collection_name
        self._embedding_provider: EmbeddingProvider | None = None

    def set_embedding_provider(self, provider: EmbeddingProvider) -> None:
        self._embedding_provider = provider

    async def search(
        self,
        query_text: str,
        expert_id: UUID,
        version_filter: dict[str, str | list[str]],
        top_k: int,
    ) -> list[tuple[KnowledgeRecord, float]]:
        """Search for semantically similar chunks.

        Applies expert_id scoping and version_filter via Qdrant payload filters.
        """
        if self._embedding_provider:
            query_vector = await self._embedding_provider.embed_query(query_text)
        else:
            # Fallback for testing
            query_vector = [0.0] * 384

        must_conditions: list[rest.Condition] = []

        # 1. Expert scoping (e.g. must match software_id associated with expert)
        # Note: The actual expert_id -> software_id resolution should happen before
        # this call, or we assume `expert_id` is stored in the payload.
        # Assuming `expert_id` is added to the chunk payload during ingestion.
        must_conditions.append(
            rest.FieldCondition(
                key="expert_id",
                match=rest.MatchValue(value=str(expert_id)),
            )
        )

        # 2. Version filtering
        # version_filter: {"major": "26", "minor": ["0", "1"]}
        for key, value in version_filter.items():
            if isinstance(value, list):
                must_conditions.append(
                    rest.FieldCondition(
                        key=f"version_{key}",
                        match=rest.MatchAny(any=value),
                    )
                )
            else:
                must_conditions.append(
                    rest.FieldCondition(
                        key=f"version_{key}",
                        match=rest.MatchValue(value=value),
                    )
                )

        query_filter = rest.Filter(must=must_conditions)

        # Execute search
        try:
            results = await self._client.query_points(
                collection_name=self._collection_name,
                query=query_vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
                with_vectors=False,
            )
        except Exception as e:
            import structlog
            structlog.get_logger(__name__).info("qdrant_search_empty_or_collection_missing", error=str(e))
            return []

        # Parse KnowledgeRecord from payload
        records: list[tuple[KnowledgeRecord, float]] = []
        for scored_point in results.points:
            payload = scored_point.payload or {}

            # The ingestion pipeline must store the serialized record here
            record_json = payload.get("knowledge_record_json")
            if not record_json:
                continue

            try:
                import json
                if isinstance(record_json, str):
                    raw_dict = json.loads(record_json)
                else:
                    raw_dict = record_json
                    
                from sip.core.contracts.knowledge import Chunk, Document, DocumentVersion, Source, Software
                record = KnowledgeRecord.model_construct(
                    chunk=Chunk.model_construct(**raw_dict.get("chunk", {})),
                    document=Document.model_construct(**raw_dict.get("document", {})),
                    document_version=DocumentVersion.model_construct(**raw_dict.get("document_version", {})),
                    source=Source.model_construct(**raw_dict.get("source", {})),
                    software=Software.model_construct(**raw_dict.get("software", {})),
                )
                records.append((record, scored_point.score))
            except Exception as e:
                import structlog
                structlog.get_logger(__name__).error("failed_to_parse_record", error=str(e), record_json=record_json[:200])

        return records

    from typing import Any
    async def get_index_stats(self) -> dict[str, Any]:
        """Get basic statistics about the vector index."""
        try:
            info = await self._client.get_collection(collection_name=self._collection_name)
            return {"document_count": getattr(info, "points_count", 0)}
        except Exception:
            return {"document_count": 0}

    async def get_document_index_state(self, document_id: UUID, expected_version_id: UUID) -> "IndexState":
        """Determine the synchronization state of a document within this index."""
        try:
            results = await self._client.query_points(
                collection_name=self._collection_name,
                query_filter=rest.Filter(
                    must=[
                        rest.FieldCondition(
                            key="document_id",
                            match=rest.MatchValue(value=str(document_id))
                        )
                    ]
                ),
                limit=1000,
                with_payload=["document_version_id"],
                with_vectors=False,
            )
            
            if not getattr(results, "points", []):
                return IndexState.MISSING
                
            found_versions = set()
            for point in results.points:
                if point.payload and "document_version_id" in point.payload:
                    found_versions.add(str(point.payload["document_version_id"]))
                    
            if not found_versions:
                return IndexState.MISSING
                
            if str(expected_version_id) in found_versions:
                return IndexState.CURRENT
                
            return IndexState.STALE
            
        except Exception:
            return IndexState.FAILED
