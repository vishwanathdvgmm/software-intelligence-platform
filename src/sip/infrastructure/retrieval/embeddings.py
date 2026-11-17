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

    def _load_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            logger.info("loading_embedding_model", model=self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    async def embed_query(self, text: str) -> list[float]:
        """Embed a single query text."""
        loop = asyncio.get_running_loop()
        model = self._load_model()
        vec = await loop.run_in_executor(
            None,
            lambda: model.encode(text, normalize_embeddings=True).tolist(),
        )
        return [float(x) for x in vec]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document chunk texts."""
        if not texts:
            return []
        loop = asyncio.get_running_loop()
        model = self._load_model()
        vecs = await loop.run_in_executor(
            None,
            lambda: model.encode(texts, normalize_embeddings=True).tolist(),
        )
        return [[float(x) for x in v] for v in vecs]

