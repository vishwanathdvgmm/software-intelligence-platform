"""FastAPI application for the SIP Core Backend.

This serves as the API boundary between the Desktop UI (Process 1)
and the SIP Core Runtime (Process 2).
"""

import json
import os
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from sip.api.bootstrap import lifespan
from sip.api.dependencies import get_container, get_db_session, get_rag_engine
from sip.core.container import ApplicationContainer
from sip.core.contracts.experts import Expert
from sip.core.contracts.llm import LLMProvider, LLMRequest, Message, MessageRole, ModelProfile
from sip.core.contracts.rag import Query
from sip.core.engine.orchestrator import AdaptiveRAGEngine
from sip.infrastructure.database.repositories import PostgresExpertRepository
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


@app.get("/api/experts", response_model=list[Expert])
async def list_experts(session: AsyncSession = Depends(get_db_session)) -> list[Expert]:
    """Return the list of available software experts from the PostgreSQL database."""
    repo = PostgresExpertRepository(session)
    return await repo.list_all()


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
        provider = settings.llm.provider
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
    model_id = "gemini-2.5-flash" if provider == LLMProvider.GEMINI else "llama3"
    return provider, model_id


@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(
    req: ChatRequest,
    engine: AdaptiveRAGEngine = Depends(get_rag_engine),
    container: ApplicationContainer = Depends(get_container),
) -> ChatResponse:
    """Process a query through the ACTUAL SIP engine pipeline."""
    start_time = time.time()

    query = Query(id=uuid4(), text=req.query, expert_id=container.actual_expert_id)

    # Run the REAL pipeline: Analyze -> Plan -> Retrieve -> Fuse -> Rerank -> Evaluate -> Optimize
    context, assessment = await engine.retrieve_context(query)

    latency_ms = (time.time() - start_time) * 1000

    # Route via CentralLLMGateway
    context_texts = "\n\n".join(
        [item.knowledge_record.chunk.text for item in context.evidence_items]
    )
    system_prompt = "You are a software intelligence assistant. Answer the query based on the retrieved context."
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

    reply = (
        f"{answer}\n\n"
        f"---\n"
        f"**Diagnostics:** Evaluated as '{assessment.sufficiency.value}' with {(assessment.confidence * 100):.1f}% confidence. "
        f"Tokens: {context.token_count}"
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
        query = Query(id=uuid4(), text=req.query, expert_id=container.actual_expert_id)
        context, _ = await engine.retrieve_context(query)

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
