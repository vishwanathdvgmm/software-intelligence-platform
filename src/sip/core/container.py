"""Application composition root.

Provides deterministic startup, dependency injection, and shutdown.
"""
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from qdrant_client import AsyncQdrantClient
import structlog
import os
from uuid import UUID, uuid4

from pathlib import Path
from sip.core.config import Settings
from sip.core.contracts.rag import RetrievalVersionSnapshot, RetrievalStrategy
from sip.core.contracts.llm import LLMProvider
from sip.core.engine.orchestrator import AdaptiveRAGEngine
from sip.infrastructure.retrieval.qdrant import QdrantSemanticRetriever
from sip.infrastructure.retrieval.bm25s_index import BM25SLexicalRetriever
from sip.infrastructure.retrieval.embeddings import SentenceTransformersEmbeddingProvider
from sip.core.protocols.retrieval import LexicalRetriever
from sip.core.contracts.knowledge import KnowledgeRecord
from sip.core.engine.analyzer import QueryAnalyzer
from sip.core.engine.planner import RetrievalPlanner
from sip.core.engine.filters import MetadataFilter
from sip.core.engine.fusion import RRFFusion
from sip.core.engine.dedup import CandidateDeduplicator
from sip.core.engine.reranker import MockCrossEncoderReranker, SentenceTransformersCrossEncoderReranker
from sip.core.engine.context import ContextOptimizer
from sip.core.engine.evaluator import EvidenceEvaluator
from sip.core.engine.gate import EvidenceGate
from sip.tools.services import BasicToolRegistry, BasicToolPermissionChecker, ToolOrchestrator
from sip.tools.standard_tools import (
    KnowledgeSearchExecutor,
    SystemInfoExecutor,
    create_knowledge_search_tool,
    create_system_info_tool,
)
from sip.llm.gateway import CentralLLMGateway
from sip.llm.adapters import GeminiProviderAdapter, OllamaProviderAdapter
from sip.agent.services import BasicAgentRuntime, BasicAgentPolicy
from sip.ingestion.service import IngestionService
from sip.experts.seeder import seed_default_experts
from sip.experts.service import ExpertLifecycleService
from sip.infrastructure.database.repositories import (
    PostgresExpertRepository,
    PostgresExpertVersionRepository,
)

logger = structlog.get_logger(__name__)

class MockLexicalRetriever(LexicalRetriever):
    async def search(self, query_text: str, expert_id: UUID, version_filter: dict[str, list[str] | str], top_k: int) -> list[tuple[KnowledgeRecord, float]]:
        return []

class ApplicationContainer:
    """Composition root for the SIP Core application."""
    
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.pg_engine: AsyncEngine | None = None
        self.async_session_maker: async_sessionmaker[AsyncSession] | None = None
        self.qdrant_client: AsyncQdrantClient | None = None
        
        # Application services
        self.rag_engine: AdaptiveRAGEngine | None = None
        self.ingestion_service: IngestionService | None = None
        self.expert_service: ExpertLifecycleService | None = None
        self.actual_expert_id: UUID = uuid4()
        
        # M6 Agent/Tool services
        self.tool_registry = BasicToolRegistry()
        self.permission_checker = BasicToolPermissionChecker()
        self.tool_orchestrator = ToolOrchestrator(self.tool_registry, self.permission_checker)
        self.llm_gateway = CentralLLMGateway()
        # Register standard adapters
        gemini_key = (
            self.settings.llm.gemini_api_key.get_secret_value()
            if self.settings.llm.gemini_api_key
            else None
        )
        self.llm_gateway.register_adapter(
            LLMProvider.GEMINI, GeminiProviderAdapter(api_key=gemini_key)
        )
        self.llm_gateway.register_adapter(
            LLMProvider.OLLAMA,
            OllamaProviderAdapter(base_url=self.settings.llm.base_url),
        )
        self.agent_policy = BasicAgentPolicy()
        self.agent_runtime = BasicAgentRuntime(self.llm_gateway, self.tool_orchestrator, self.agent_policy)
        
    async def start(self) -> None:
        """Initialize infrastructure clients and services."""
        logger.info("app.container.start", msg="Initializing application container")
        
        # PostgreSQL
        self.pg_engine = create_async_engine(self.settings.postgres.dsn)
        self.async_session_maker = async_sessionmaker(self.pg_engine, expire_on_commit=False)
        
        # Qdrant
        api_key_str = self.settings.qdrant.api_key.get_secret_value() if self.settings.qdrant.api_key else None
        
        self.qdrant_client = AsyncQdrantClient(
            host=self.settings.qdrant.host,
            port=self.settings.qdrant.port,
            api_key=api_key_str,
            check_compatibility=False
        )

        # Ensure default Qdrant collection exists
        try:
            exists = await self.qdrant_client.collection_exists("sip_knowledge")
            if not exists:
                from qdrant_client.http import models as rest
                await self.qdrant_client.create_collection(
                    collection_name="sip_knowledge",
                    vectors_config=rest.VectorParams(
                        size=self.settings.embedding.dimension,
                        distance=rest.Distance.COSINE,
                    ),
                )
                logger.info("qdrant.collection_created", collection="sip_knowledge")
        except Exception as e:
            logger.warning("qdrant.collection_init_skipped", error=str(e))
        
        # Seed default experts & resolve active expert
        if self.async_session_maker:
            try:
                async with self.async_session_maker() as session:
                    primary_expert = await seed_default_experts(session)
                    self.actual_expert_id = primary_expert.id
                    expert_repo = PostgresExpertRepository(session)
                    version_repo = PostgresExpertVersionRepository(session)
                    self.expert_service = ExpertLifecycleService(expert_repo, version_repo)
            except Exception as e:
                logger.warning("expert_seeding_skipped", error=str(e))

        snapshot = RetrievalVersionSnapshot(
            expert_id=self.actual_expert_id,
            expert_version="1.0",
            embedding_model=self.settings.embedding.model,
            embedding_model_version=self.settings.embedding.model_version,
            embedding_dimension=self.settings.embedding.dimension,
            reranker_model=self.settings.reranker.model,
            reranker_model_version=self.settings.reranker.model_version,
            semantic_top_k=5,
            lexical_top_k=5,
            rerank_top_k=3,
            strategy=RetrievalStrategy.HYBRID,
        )

        # Real embedding provider
        self.embedding_provider = SentenceTransformersEmbeddingProvider(
            model_name=self.settings.embedding.model
        )
        semantic_retriever = QdrantSemanticRetriever(client=self.qdrant_client)
        semantic_retriever.set_embedding_provider(self.embedding_provider)

        # Real BM25S lexical index (with fallback if empty)
        lexical_retriever = BM25SLexicalRetriever(index_dir=Path("data/indices/bm25s"))

        # Real Cross-Encoder reranker
        self.reranker = SentenceTransformersCrossEncoderReranker(
            model_name=self.settings.reranker.model
        )

        self.rag_engine = AdaptiveRAGEngine(
            analyzer=QueryAnalyzer(),
            planner=RetrievalPlanner(current_version_snapshot=snapshot),
            semantic_retriever=semantic_retriever,
            lexical_retriever=lexical_retriever,
            metadata_filter=MetadataFilter(),
            fusion=RRFFusion(),
            deduplicator=CandidateDeduplicator(),
            reranker=self.reranker,
            optimizer=ContextOptimizer(),
            evaluator=EvidenceEvaluator(),
            gate=EvidenceGate(),
            timeout_seconds=60.0,
        )

        # Pre-warm embedding model in background so user queries are fast
        try:
            import asyncio
            asyncio.create_task(self.embedding_provider.embed_query("warmup"))
        except Exception:
            pass

        # Ingestion service
        self.ingestion_service = IngestionService(
            session_maker=self.async_session_maker,
            qdrant_client=self.qdrant_client,
            embedding_provider=self.embedding_provider,
            bm25s_dir=Path("data/indices/bm25s"),
            default_expert_id=self.actual_expert_id,
        )

        # Register standard tools
        self.tool_registry.register(
            create_knowledge_search_tool(),
            KnowledgeSearchExecutor(self.rag_engine, self.actual_expert_id),
        )
        self.tool_registry.register(
            create_system_info_tool(),
            SystemInfoExecutor(),
        )

        logger.info("app.container.started", msg="Application container started successfully")
        
    async def stop(self) -> None:
        """Close infrastructure clients gracefully."""
        logger.info("app.container.stop", msg="Stopping application container")
        if self.pg_engine:
            await self.pg_engine.dispose()
        if self.qdrant_client:
            await self.qdrant_client.close()
        logger.info("app.container.stopped", msg="Application container stopped")

    def get_db_session(self) -> AsyncSession:
        """Create a new database session."""
        if not self.async_session_maker:
            raise RuntimeError("Database not initialized")
        return self.async_session_maker()
