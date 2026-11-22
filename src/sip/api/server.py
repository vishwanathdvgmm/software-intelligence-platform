"""FastAPI application for the SIP Core Backend.

This serves as the API boundary between the Desktop UI (Process 1)
and the SIP Core Runtime (Process 2).
"""

import json
import os
import time
from typing import Any
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from sip.api.bootstrap import lifespan
from sip.api.dependencies import get_container, get_db_session, get_rag_engine
from sip.core.container import ApplicationContainer
from sip.core.contracts.experts import Expert, ExpertConfig, ExpertStatus
from sip.core.contracts.llm import LLMProvider, LLMRequest, Message, MessageRole, ModelProfile
from sip.core.contracts.rag import Query
from sip.core.engine.orchestrator import AdaptiveRAGEngine
from sip.infrastructure.database.repositories import (
    PostgresExpertRepository,
    PostgresExpertVersionRepository,
)
from sip.experts.service import ExpertLifecycleService
from sip.observability.metrics import get_metrics_collector
from sip.observability.middleware import ObservabilityMiddleware
from sip.security.middleware import SecurityMiddleware

app = FastAPI(
    title="SIP Core API",
    description="Software Intelligence Platform Backend API",
    version="0.1.0",
    lifespan=lifespan,
)

# In a desktop app, UI (Tauri) usually talks to localhost
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For dev. For prod, restrict to Tauri's custom protocol/localhost
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security middleware: Authentication and Rate Limiting
app.add_middleware(SecurityMiddleware)

# Observability middleware: correlation IDs, latency recording, structured log binding
app.add_middleware(ObservabilityMiddleware)

from sip.core.contracts.api import HealthStatus


@app.get("/api/health", response_model=HealthStatus)
async def health_check() -> HealthStatus:
    """Check the health of the SIP Core Runtime."""
    return HealthStatus(status="healthy", version="0.1.0")


@app.get("/api/metrics")
async def metrics() -> dict[str, object]:
    """Return a point-in-time snapshot of runtime metrics."""
    collector = get_metrics_collector()
    return collector.snapshot()


@app.get("/api/protected")
async def protected_route() -> dict[str, str]:
    """A sample protected endpoint to test authentication."""
    return {"message": "You have accessed a protected resource!"}


# ---------------------------------
# Phase 6: Expert Management API (PostgreSQL)
# ---------------------------------


class CreateExpertRequest(BaseModel):
    name: str
    slug: str
    description: str = ""
    system_prompt: str | None = None


class TransitionExpertRequest(BaseModel):
    target_status: str
    note: str = ""


@app.get("/api/experts", response_model=list[Expert])
async def list_experts(session: AsyncSession = Depends(get_db_session)) -> list[Expert]:
    """Return the list of available software experts from the PostgreSQL database."""
    repo = PostgresExpertRepository(session)
    return await repo.list_all()


@app.post("/api/experts", response_model=Expert)
async def create_expert(
    req: CreateExpertRequest,
    session: AsyncSession = Depends(get_db_session),
) -> Expert:
    """Create a new Software Expert."""
    repo = PostgresExpertRepository(session)
    version_repo = PostgresExpertVersionRepository(session)
    service = ExpertLifecycleService(repo, version_repo)
    config = (
        ExpertConfig(system_prompt=req.system_prompt)
        if req.system_prompt
        else ExpertConfig()
    )
    expert = await service.create_expert(
        name=req.name,
        slug=req.slug,
        description=req.description,
        config=config,
    )
    await session.commit()
    return expert


@app.get("/api/experts/{expert_id}", response_model=Expert)
async def get_expert(
    expert_id: UUID,
    session: AsyncSession = Depends(get_db_session),
) -> Expert:
    """Get a specific expert by ID."""
    repo = PostgresExpertRepository(session)
    expert = await repo.get(expert_id)
    if not expert:
        raise HTTPException(status_code=404, detail="Expert not found")
    return expert


@app.post("/api/experts/{expert_id}/transition", response_model=Expert)
async def transition_expert(
    expert_id: UUID,
    req: TransitionExpertRequest,
    session: AsyncSession = Depends(get_db_session),
) -> Expert:
    """Transition an expert to a new lifecycle state."""
    repo = PostgresExpertRepository(session)
    version_repo = PostgresExpertVersionRepository(session)
    service = ExpertLifecycleService(repo, version_repo)
    try:
        status = ExpertStatus(req.target_status)
        expert = await service.transition(expert_id, status, reason=req.note or "")
        await session.commit()
        return expert
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---------------------------------
# Chat Route
# ---------------------------------


class ChatRequest(BaseModel):
    query: str
    expert_id: str | None = None


class ChatResponse(BaseModel):
    reply: str
    latency_ms: float
    sources: list[str]
    pipeline_diagnostics: dict[str, str]


def _get_llm_config(container: ApplicationContainer) -> tuple[LLMProvider, str]:
    """Resolve LLM provider and model safely from container settings with fallback."""
    settings = getattr(container, "settings", None)
    if settings and hasattr(settings, "llm"):
        raw_provider = settings.llm.provider
        provider = LLMProvider(str(raw_provider.value if hasattr(raw_provider, "value") else raw_provider))
        model_id = settings.llm.model
        if provider == LLMProvider.GEMINI and not (
            settings.llm.gemini_api_key
            or os.environ.get("GEMINI_API_KEY")
            or os.environ.get("SIP_GEMINI_API_KEY")
        ):
            provider = LLMProvider.OLLAMA
            model_id = "llama3"
        return provider, model_id

    # Fallback when container has no settings (e.g. in test mocks)
    has_gemini = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("SIP_GEMINI_API_KEY"))
    provider = LLMProvider.GEMINI if has_gemini else LLMProvider.OLLAMA
    model_id = "gemini-3.1-flash-lite" if provider == LLMProvider.GEMINI else "llama3"
    return provider, model_id


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(
    req: ChatRequest,
    engine: AdaptiveRAGEngine = Depends(get_rag_engine),
    container: ApplicationContainer = Depends(get_container),
) -> ChatResponse:
    """Process a query through the ACTUAL SIP engine pipeline."""
    start_time = time.time()

    from uuid import UUID
    expert_uuid = UUID(req.expert_id) if req.expert_id else container.actual_expert_id
    query = Query(id=uuid4(), text=req.query, expert_id=expert_uuid)

    # Run the REAL pipeline: Analyze -> Plan -> Retrieve -> Fuse -> Rerank -> Evaluate -> Optimize
    try:
        context, assessment = await engine.retrieve_context(query)
    except Exception as e:
        import structlog
        structlog.get_logger(__name__).warning("rag.retrieval_fallback", error=str(e), query_id=str(query.id))
        from sip.core.contracts.rag import Context, EvidenceSufficiency, EvidenceSufficiencyAssessment
        context = Context(query_id=query.id, evidence_items=(), token_count=0, rendered_text="")
        assessment = EvidenceSufficiencyAssessment(
            query_id=query.id,
            sufficiency=EvidenceSufficiency.INSUFFICIENT,
            confidence=0.0,
            missing_aspects=(f"Retrieval fallback: {e!s}",),
        )

    latency_ms = (time.time() - start_time) * 1000

    # Route via CentralLLMGateway with Domain Boundary Enforcement
    context_texts = "\n\n".join(
        [item.knowledge_record.chunk.text for item in context.evidence_items]
    )

    # Resolve expert metadata for domain boundary enforcement
    expert_name = "Software Intelligence Agent"
    expert_desc = "Specialized software architecture and engineering assistant"
    expert_domains: list[str] = []

    if expert_uuid and container.async_session_maker:
        try:
            async with container.async_session_maker() as session:
                repo = PostgresExpertRepository(session)
                exp = await repo.get(expert_uuid)
                if exp:
                    expert_name = exp.name
                    expert_desc = exp.description
                    expert_domains = getattr(exp, "domains", []) or []
        except Exception:
            pass

    domain_text = f"Domains: {', '.join(expert_domains)}" if expert_domains else ""
    system_prompt = (
        f"You are {expert_name}, an expert assistant in the Software Intelligence Platform (SIP).\n"
        f"Specialization: {expert_desc}. {domain_text}\n\n"
        "STRICT DOMAIN EXPERTISE & BOUNDARY POLICY:\n"
        f"1. You must STRICTLY and ONLY answer questions relevant to your domain of expertise ({expert_name}: {expert_desc}).\n"
        "2. If the user asks a question outside your specific domain (for example, asking Docker/containerization questions when you are FastAPI Expert, or asking frontend/CSS/React questions when you are Docker Expert):\n"
        f"   - You MUST politely decline to answer the out-of-domain question.\n"
        f"   - State: 'As {expert_name}, I am strictly specialized in {expert_desc}. Your question is outside my domain. Please switch to the appropriate domain expert in the sidebar.'\n"
        "   - DO NOT provide the code or detailed solution for the out-of-domain topic.\n"
        "3. If the question IS within your domain, answer clearly, accurately, with deep technical rigor and concrete code examples.\n"
        "4. If documentation context is provided below, ground your answer in it."
    )
    user_prompt = (
        f"Context:\n{context_texts}\n\nQuery: {query.text}" if context_texts else query.text
    )

    provider, model_id = _get_llm_config(container)

    llm_req = LLMRequest(
        model_profile=ModelProfile(provider=provider, model_id=model_id, context_window=8192),
        messages=(
            Message(role=MessageRole.SYSTEM, content=system_prompt),
            Message(role=MessageRole.USER, content=user_prompt),
        ),
    )

    try:
        llm_resp = await container.llm_gateway.generate(llm_req)
        answer = llm_resp.content
    except Exception as e:
        if context.evidence_items:
            preview = "\n\n".join(
                [
                    f"Evidence: {item.knowledge_record.chunk.text[:200]}..."
                    for item in context.evidence_items[:3]
                ]
            )
            answer = f"Retrieved relevant evidence ({len(context.evidence_items)} chunks) but LLM generation unavailable: {e!s}\n\n{preview}"
        else:
            answer = f"Generation error ({e!s}). Please ensure LLM provider is running."

    if context.evidence_items:
        diag = (
            f"Evaluated as '{assessment.sufficiency.value}' with {(assessment.confidence * 100):.1f}% confidence. "
            f"Tokens: {context.token_count}"
        )
    else:
        diag = (
            f"Direct LLM response (evaluated as '{assessment.sufficiency.value}' - no indexed chunks retrieved for this expert yet). "
            f"Tokens: {context.token_count}"
        )

    reply = (
        f"{answer}\n\n"
        f"---\n"
        f"**Diagnostics:** {diag}"
    )

    sources = list(set([item.knowledge_record.source.url for item in context.evidence_items]))

    return ChatResponse(
        reply=reply,
        latency_ms=round(latency_ms, 2),
        sources=sources,
        pipeline_diagnostics={
            "sufficiency": assessment.sufficiency.value,
            "confidence": str(assessment.confidence),
            "tokens": str(context.token_count),
        },
    )


@app.post("/api/chat/stream")
async def chat_stream_endpoint(
    req: ChatRequest,
    engine: AdaptiveRAGEngine = Depends(get_rag_engine),
    container: ApplicationContainer = Depends(get_container),
) -> StreamingResponse:
    """Stream response tokens for desktop UI via SSE."""

    async def event_generator() -> AsyncIterator[str]:
        from uuid import UUID

        expert_uuid = UUID(req.expert_id) if req.expert_id else container.actual_expert_id
        query = Query(id=uuid4(), text=req.query, expert_id=expert_uuid)
        try:
            context, _ = await engine.retrieve_context(query)
        except Exception as e:
            from sip.core.contracts.rag import Context
            context = Context(query_id=query.id, evidence_items=(), token_count=0, rendered_text="")

        provider, model_id = _get_llm_config(container)
        context_texts = "\n\n".join(
            [item.knowledge_record.chunk.text for item in context.evidence_items]
        )
        user_prompt = (
            f"Context:\n{context_texts}\n\nQuery: {query.text}" if context_texts else query.text
        )

        llm_req = LLMRequest(
            model_profile=ModelProfile(provider=provider, model_id=model_id, context_window=8192),
            messages=(
                Message(
                    role=MessageRole.SYSTEM, content="You are a software intelligence assistant."
                ),
                Message(role=MessageRole.USER, content=user_prompt),
            ),
        )

        try:
            async for chunk in container.llm_gateway.stream(llm_req):
                yield f"data: {json.dumps({'content': chunk.content})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'content': f' [Error: {e!s}]'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/api/knowledge/stats")
async def knowledge_stats(
    container: ApplicationContainer = Depends(get_container),
) -> dict[str, object]:
    """Return knowledge base statistics."""
    try:
        from sqlalchemy import text

        async with container.get_db_session() as session:
            doc_count = await session.scalar(text("SELECT count(*) FROM documents")) or 0
            chunk_count = await session.scalar(text("SELECT count(*) FROM chunks")) or 0
        return {
            "total_documents": int(doc_count),
            "total_chunks": int(chunk_count),
            "vector_index_size_mb": 0.0,
            "last_sync": datetime.now(UTC).isoformat(),
        }
    except Exception:
        return {
            "total_documents": 0,
            "total_chunks": 0,
            "vector_index_size_mb": 0.0,
            "last_sync": datetime.now(UTC).isoformat(),
        }


class IngestRequest(BaseModel):
    url: str
    software_name: str
    version_tag: str = "latest"
    expert_id: str | None = None
    max_depth: int = 2
    max_pages: int = 50


class IngestResponse(BaseModel):
    job_id: str
    status: str
    url: str


@app.post("/api/ingest", response_model=IngestResponse)
async def trigger_ingest(
    req: IngestRequest,
    container: ApplicationContainer = Depends(get_container),
) -> IngestResponse:
    """Trigger background documentation ingestion for a URL."""
    if not container.ingestion_service:
        raise HTTPException(status_code=503, detail="Ingestion service is not initialized")
    from uuid import UUID

    expert_uuid = UUID(req.expert_id) if req.expert_id else None
    job = container.ingestion_service.start_ingestion(
        url=req.url,
        software_name=req.software_name,
        version_tag=req.version_tag,
        expert_id=expert_uuid,
        max_depth=req.max_depth,
        max_pages=req.max_pages,
    )
    return IngestResponse(job_id=job.job_id, status=job.status, url=job.url)


class FileUploadIngestRequest(BaseModel):
    filename: str
    content: str
    software_name: str = "User Upload"
    expert_id: str | None = None


@app.post("/api/ingest/file")
async def ingest_file_endpoint(
    req: FileUploadIngestRequest,
    container: ApplicationContainer = Depends(get_container),
) -> dict[str, Any]:
    """Ingest uploaded document text/markdown directly into knowledge storage & index."""
    if not container.ingestion_service:
        raise HTTPException(status_code=503, detail="Ingestion service is not initialized")
    from uuid import UUID

    expert_uuid = UUID(req.expert_id) if req.expert_id else None
    res = await container.ingestion_service.ingest_document_text(
        title=req.filename,
        content=req.content,
        software_name=req.software_name,
        expert_id=expert_uuid,
    )
    return res


@app.get("/api/documents")
async def list_documents(
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """List all ingested documents and their chunk counts in knowledge storage."""
    from sqlalchemy import func, select
    from sip.infrastructure.database.models import DocumentModel, DocumentVersionModel, ChunkModel

    try:
        stmt = (
            select(
                DocumentModel.id,
                DocumentModel.title,
                DocumentModel.url,
                DocumentModel.document_type,
                func.coalesce(DocumentVersionModel.raw_size_bytes, 0).label("raw_size_bytes"),
                func.count(ChunkModel.id).label("chunk_count"),
            )
            .outerjoin(DocumentVersionModel, DocumentVersionModel.document_id == DocumentModel.id)
            .outerjoin(ChunkModel, ChunkModel.document_id == DocumentModel.id)
            .group_by(
                DocumentModel.id,
                DocumentModel.title,
                DocumentModel.url,
                DocumentModel.document_type,
                DocumentVersionModel.raw_size_bytes,
            )
        )
        rows = (await session.execute(stmt)).all()

        docs = []
        for r in rows:
            docs.append({
                "id": str(r[0]),
                "title": r[1] or "Untitled Document",
                "url": r[2] or "",
                "document_type": str(r[3]) if r[3] else "file",
                "file_size_bytes": r[4] or 0,
                "chunk_count": r[5] or 0,
                "status": "indexed",
            })
        return docs
    except Exception as e:
        import structlog
        structlog.get_logger(__name__).warning("list_documents_failed", error=str(e))
        return []


@app.get("/api/ingest/jobs")
async def list_ingest_jobs(
    container: ApplicationContainer = Depends(get_container),
) -> list[dict[str, Any]]:
    """List all recent ingestion jobs."""
    if not container.ingestion_service:
        return []
    return [j.model_dump(mode="json") for j in container.ingestion_service.list_jobs()]


@app.get("/api/ingest/jobs/{job_id}")
async def get_ingest_job(
    job_id: str,
    container: ApplicationContainer = Depends(get_container),
) -> dict[str, Any]:
    """Get the current progress or status of an ingestion job."""
    if not container.ingestion_service:
        raise HTTPException(status_code=503, detail="Ingestion service is not initialized")
    job = container.ingestion_service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return job.model_dump(mode="json")


class AgentChatResponse(BaseModel):
    reply: str
    latency_ms: float
    steps_taken: int
    tool_calls_made: int
    status: str


@app.post("/api/agent/chat", response_model=AgentChatResponse)
async def agent_chat_endpoint(
    req: ChatRequest, container: ApplicationContainer = Depends(get_container)
) -> AgentChatResponse:
    """Process a query through the integrated M6 Agent runtime."""
    expert_context = {
        "expert_id": str(container.actual_expert_id),
        "expert_name": "Senior Software Architect",
    }

    execution = await container.agent_runtime.run(expert_context, req.query)

    reply_text = (
        execution.final_response
        if execution.final_response
        else f"Agent completed execution with status: {execution.status}"
    )

    return AgentChatResponse(
        reply=reply_text,
        latency_ms=execution.total_latency_ms or 0.0,
        steps_taken=execution.steps_taken,
        tool_calls_made=execution.tool_calls_made,
        status=execution.status.value if execution.status else "unknown",
    )
