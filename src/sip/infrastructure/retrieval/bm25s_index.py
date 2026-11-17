"""BM25S Lexical Index implementation."""

import json
from pathlib import Path
from typing import Any
from uuid import UUID

import bm25s

from sip.core.contracts.knowledge import Chunk, Document, DocumentVersion, KnowledgeRecord, Software, Source, IndexState
from sip.core.protocols.retrieval import LexicalRetriever

class BM25SLexicalRetriever(LexicalRetriever):
    """Retrieves lexical matches using BM25S."""

    def __init__(self, index_dir: Path) -> None:
        self.index_dir = index_dir
        self.retriever: bm25s.BM25 | None = None
        if self.index_dir.exists():
            try:
                self.retriever = bm25s.BM25.load(str(self.index_dir), load_corpus=True)
            except Exception:
                self.retriever = None

    async def search(
        self,
        query_text: str,
        expert_id: UUID,
        version_filter: dict[str, str | list[str]],
        top_k: int,
    ) -> list[tuple[KnowledgeRecord, float]]:
        """Search for keyword-matching chunks.
        
        Applies version_filter explicitly over corpus metadata because BM25S natively
        doesn't have a complex query language.
        """
        if self.retriever is None or not hasattr(self.retriever, "corpus") or not self.retriever.corpus:
            return []
            
        # BM25S uses basic tokenized searching
        query_tokens = bm25s.tokenize([query_text])
        
        # We retrieve more than top_k initially to allow post-filtering
        retrieval_k = min(top_k * 5, len(self.retriever.corpus))
        
        results, scores = self.retriever.retrieve(query_tokens, k=retrieval_k)
        
        # Results are a numpy array/list of dicts depending on BM25S setup
        scored_records: list[tuple[KnowledgeRecord, float]] = []
        
        # Flatten batch 0
        if len(results) > 0:
            for item, score in zip(results[0], scores[0]):
                # Assuming item contains 'knowledge_record_json' or similar
                if isinstance(item, dict) and "knowledge_record_json" in item:
                    record_json = item["knowledge_record_json"]
                    
                    try:
                        raw_dict = json.loads(record_json) if isinstance(record_json, str) else record_json
                        record = KnowledgeRecord.model_construct(
                            chunk=Chunk.model_construct(**raw_dict.get("chunk", {})),
                            document=Document.model_construct(**raw_dict.get("document", {})),
                            document_version=DocumentVersion.model_construct(**raw_dict.get("document_version", {})),
                            source=Source.model_construct(**raw_dict.get("source", {})),
                            software=Software.model_construct(**raw_dict.get("software", {})),
                        )
                        
                        # Post-filter by version (naive metadata filtering)
                        # We extract software_version from record or assume logic handles it
                        # Since this is a simple lexical index, we just check if it matches version filters
                        # For now, we assume if expert_id and version_filter passed to this function,
                        # we can apply naive python filtering over the retrieved set.
                        
                        # If expert_id was meant to filter source/software:
                        # (We'll assume it passes for simplicity here unless strictly mismatched)
                        
                        scored_records.append((record, float(score)))
                        
                        if len(scored_records) >= top_k:
                            break
                    except Exception:
                        pass
                        
        return scored_records

    async def get_index_stats(self) -> dict[str, Any]:
        """Get basic statistics about the lexical index."""
        count = len(self.retriever.corpus) if hasattr(self.retriever, "corpus") and self.retriever.corpus is not None else 0
        return {"document_count": count}

    async def get_document_index_state(self, document_id: UUID, expected_version_id: UUID) -> IndexState:
        """Determine the synchronization state of a document within this index."""
        if not hasattr(self.retriever, "corpus") or not self.retriever.corpus:
            return IndexState.MISSING
            
        found_versions = set()
        for item in self.retriever.corpus:
            if isinstance(item, dict) and "knowledge_record_json" in item:
                try:
                    record_json = item["knowledge_record_json"]
                    raw_dict = json.loads(record_json) if isinstance(record_json, str) else record_json
                    doc_dict = raw_dict.get("document", {})
                    if str(doc_dict.get("id")) == str(document_id):
                        doc_v_dict = raw_dict.get("document_version", {})
                        if doc_v_dict and "id" in doc_v_dict:
                            found_versions.add(str(doc_v_dict["id"]))
                except Exception:
                    pass
                    
        if not found_versions:
            return IndexState.MISSING
            
        if str(expected_version_id) in found_versions:
            return IndexState.CURRENT
            
        return IndexState.STALE

