"""Embedding Providers for SIP.

Provides concrete implementations of EmbeddingProvider using local
SentenceTransformers or remote providers.
"""

from __future__ import annotations

import asyncio
from typing import Any

from sip.core.logging import get_logger
from sip.core.protocols.retrieval import EmbeddingProvider

logger = get_logger(__name__)


class SentenceTransformersEmbeddingProvider(EmbeddingProvider):
    """Local embedding provider powered by sentence-transformers."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model: Any = None
        self._load_failed = False

    def _get_model(self) -> Any:
        if self._model is None and not self._load_failed:
            try:
                from sentence_transformers import SentenceTransformer

                logger.info("loading_embedding_model", model=self.model_name)
                self._model = SentenceTransformer(self.model_name)
            except Exception as e:
                logger.warning(
                    "failed_to_load_embedding_model",
                    error=str(e),
                    model=self.model_name,
                )
                self._load_failed = True
                self._model = None
        return self._model

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single query text asynchronously without blocking the event loop."""
        loop = asyncio.get_running_loop()

        def _encode() -> list[float]:
            model = self._get_model()
            if model is None:
                return [0.0] * 384
            res = model.encode(text, normalize_embeddings=True)
            return [float(x) for x in res.tolist()]

        try:
            vec = await loop.run_in_executor(None, _encode)
            return [float(x) for x in vec]
        except Exception as e:
            logger.warning("embed_query_failed", error=str(e))
            return [0.0] * 384

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document chunk texts without blocking the event loop."""
        if not texts:
            return []
        loop = asyncio.get_running_loop()

        def _encode_batch() -> list[list[float]]:
            model = self._get_model()
            if model is None:
                return [[0.0] * 384 for _ in texts]
            res = model.encode(texts, normalize_embeddings=True)
            return [[float(x) for x in row] for row in res.tolist()]

        try:
            vecs = await loop.run_in_executor(None, _encode_batch)
            return [[float(x) for x in v] for v in vecs]
        except Exception as e:
            logger.warning("embed_documents_failed", error=str(e))
            return [[0.0] * 384 for _ in texts]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Protocol method satisfying sip.core.protocols.ingestion.Embedder."""
        return await self.embed_documents(texts)
