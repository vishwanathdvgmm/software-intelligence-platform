"""Neural Cross-Encoder Reranker and test doubles."""

from __future__ import annotations

import logging
from typing import Any

from sip.core.contracts.rag import Evidence, Query, RetrievalPlan, RetrievalResult
from sip.core.protocols.rag import RerankerProtocol

logger = logging.getLogger(__name__)


class SentenceTransformersCrossEncoderReranker(RerankerProtocol):
    """Production Cross-Encoder reranker using sentence-transformers."""

    def __init__(
        self,
        model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        device: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self._model: Any = None
        self._load_failed = False

    def _ensure_model(self) -> Any:
        if self._model is not None or self._load_failed:
            return self._model
        try:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, device=self.device)
            logger.info("Cross-encoder model %s loaded successfully", self.model_name)
        except Exception as e:
            logger.warning(
                "Failed to load CrossEncoder model %s (%s). Falling back to fusion scores.",
                self.model_name,
                e,
            )
            self._load_failed = True
            self._model = None
        return self._model

    async def rerank(
        self, query: Query, result: RetrievalResult, plan: RetrievalPlan
    ) -> list[Evidence]:
        """Rerank candidates using neural cross-encoder scores."""
        if not result.candidates:
            return []

        candidates = list(result.candidates)
        import asyncio
        loop = asyncio.get_running_loop()

        def _predict_sync() -> list[tuple[Any, float]]:
            model = self._ensure_model()
            if model is not None:
                pairs = [
                    [query.text, cand.knowledge_record.chunk.text]
                    for cand in candidates
                ]
                raw_scores = model.predict(pairs)
                scored = [
                    (cand, float(score))
                    for cand, score in zip(candidates, raw_scores, strict=False)
                ]
                scored.sort(key=lambda x: x[1], reverse=True)
                return scored
            return [(cand, cand.score) for cand in candidates]

        try:
            scored = await loop.run_in_executor(None, _predict_sync)
        except Exception as e:
            logger.warning("Cross-encoder inference failed: %s; using fusion rank", e)
            scored = [(cand, cand.score) for cand in candidates]

        reranked: list[Evidence] = []
        for i, (cand, score) in enumerate(scored[: plan.rerank_top_k]):
            reranked.append(
                Evidence(
                    chunk_id=cand.chunk_id,
                    knowledge_record=cand.knowledge_record,
                    reranker_score=score,
                    rank=i + 1,
                    fusion_score=cand.score,
                )
            )
        return reranked


class MockCrossEncoderReranker:
    """Mock Reranker for M2 testing without direct ML SDK dependencies."""

    def __init__(self, model_name: str = "mock-model") -> None:
        """Initialize the mock reranker."""
        self.model_name = model_name

    async def rerank(
        self, query: Query, result: RetrievalResult, plan: RetrievalPlan
    ) -> list[Evidence]:
        """Rerank the fused candidates using mock scores."""
        if not result.candidates:
            return []

        candidates = list(result.candidates)
        reranked = []
        for i, cand in enumerate(candidates[: plan.rerank_top_k]):
            reranked.append(
                Evidence(
                    chunk_id=cand.chunk_id,
                    knowledge_record=cand.knowledge_record,
                    reranker_score=10.0 - i,  # Mock score
                    rank=i + 1,
                    fusion_score=cand.score,
                )
            )
        return reranked
