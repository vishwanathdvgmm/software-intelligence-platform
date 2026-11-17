"""System Acceptance Tests — Phase 11."""

import pytest
from fastapi.testclient import TestClient
from typing import Generator

from sip.api.server import app
from sip.security.auth import APIKeyAuth, Role

@pytest.fixture
def auth_header() -> dict[str, str]:
    # We bypass actual db setup in unit tests if possible, but let's see what fails
    # Let's use the API key setup
    auth_provider = APIKeyAuth()
    auth_provider.register_key("test_api_key_admin", "user_1", Role.ADMIN)
    
    # We must mock the get_auth to return our auth_provider
    return {"Authorization": "Bearer test_api_key_admin"}

@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as client:
        yield client

def test_system_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["version"] == "0.1.0"

def test_system_metrics(client: TestClient) -> None:
    response = client.get("/api/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "uptime_seconds" in data
    assert "requests_total" in data

def test_protected_route_unauthenticated(client: TestClient) -> None:
    response = client.get("/api/protected")
    assert response.status_code == 401

def test_protected_route_authenticated(client: TestClient, auth_header: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    from sip.security.auth import get_auth, APIKeyAuth
    auth_provider = APIKeyAuth()
    auth_provider.register_key("test_api_key_admin", "user_1", Role.ADMIN)
    monkeypatch.setattr("sip.security.middleware.get_auth", lambda: auth_provider)
    
    response = client.get("/api/protected", headers=auth_header)
    assert response.status_code == 200

def test_agent_chat_endpoint_integrated(client: TestClient, auth_header: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    from sip.security.auth import get_auth, APIKeyAuth
    auth_provider = APIKeyAuth()
    auth_provider.register_key("test_api_key_admin", "user_1", Role.ADMIN)
    monkeypatch.setattr("sip.security.middleware.get_auth", lambda: auth_provider)
    
    # Mock container to not connect to real DB during unit tests unless real DB is up
    from sip.core.container import ApplicationContainer
    import sip.api.server
    import sip.api.dependencies
    from uuid import uuid4
    from sip.agent.services import BasicAgentRuntime
    from sip.core.contracts.tools import AgentExecution, AgentStatus
    
    class MockRuntime:
        async def run(self, expert_context: dict[str, object], query: str) -> AgentExecution:
            return AgentExecution(
                expert_id=uuid4(),
                max_steps=10,
                max_tool_calls=10,
                granted_permissions=frozenset(),
                status=AgentStatus.COMPLETED,
                steps_taken=3,
                tool_calls_made=2,
                total_latency_ms=150.0,
                tokens_used=100
            )

    class MockContainer:
        actual_expert_id = uuid4()
        agent_runtime = MockRuntime()
        
    app.dependency_overrides[sip.api.dependencies.get_container] = lambda: MockContainer()
    
    payload = {"query": "Hello Agent!"}
    response = client.post("/api/agent/chat", json=payload, headers=auth_header)
    assert response.status_code == 200
    data = response.json()
    assert "Agent completed execution" in data["reply"]
    assert data["status"] == "completed"
    
    app.dependency_overrides.clear()

def test_knowledge_stats_endpoint(client: TestClient) -> None:
    response = client.get("/api/knowledge/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_documents" in data
    assert "total_chunks" in data
    assert "last_sync" in data

def test_chat_stream_endpoint(client: TestClient, auth_header: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> None:
    from sip.security.auth import get_auth, APIKeyAuth, Role
    auth_provider = APIKeyAuth()
    auth_provider.register_key("test_api_key_admin", "user_1", Role.ADMIN)
    monkeypatch.setattr("sip.security.middleware.get_auth", lambda: auth_provider)

    from sip.core.contracts.knowledge import KnowledgeRecord, Chunk, Document, DocumentVersion, Source, Software, SourceType, AuthorityLevel
    from sip.core.contracts.rag import Context, EvidenceSufficiencyAssessment, EvidenceSufficiency, Evidence
    from uuid import uuid4

    class MockEngine:
        async def retrieve_context(self, query):
            chunk = Chunk(
                id=uuid4(), document_version_id=uuid4(), document_id=uuid4(), software_id=uuid4(),
                source_id=uuid4(), source_type=SourceType.OFFICIAL_DOCS, authority_level=AuthorityLevel.OFFICIAL,
                text="Streamed context snippet", position_in_section=0, position_in_document=0, content_hash="b"*64
            )
            doc = Document(id=uuid4(), source_id=uuid4(), software_id=uuid4(), url="https://docs.docker.com", title="Docker")
            dv = DocumentVersion(id=uuid4(), document_id=uuid4(), content_hash="b"*64, version_number=1)
            src = Source(id=uuid4(), software_id=uuid4(), url="https://docs.docker.com", source_type=SourceType.OFFICIAL_DOCS)
            sw = Software(id=uuid4(), name="Docker", slug="docker")
            kr = KnowledgeRecord(chunk=chunk, document=doc, document_version=dv, source=src, software=sw)
            ev = Evidence(chunk_id=chunk.id, knowledge_record=kr, reranker_score=1.0, rank=1, fusion_score=1.0)
            ctx = Context(query_id=query.id, evidence_items=(ev,), token_count=10, rendered_text="Streamed context snippet")
            assess = EvidenceSufficiencyAssessment(query_id=query.id, sufficiency=EvidenceSufficiency.SUFFICIENT, confidence=0.95, reasoning="Good")
            return ctx, assess

    from sip.core.contracts.llm import LLMResponse, FinishReason, TokenUsage, LLMProvider
    class MockGateway:
        async def stream(self, req):
            yield LLMResponse(
                request_id=req.id,
                content="Streamed answer chunk",
                finish_reason=FinishReason.STOP,
                usage=TokenUsage(input_tokens=5, output_tokens=5, total_tokens=10),
                model_used="test",
                provider=LLMProvider.OLLAMA,
            )

    class MockContainerForStream:
        actual_expert_id = uuid4()
        llm_gateway = MockGateway()
        rag_engine = MockEngine()

    import sip.api.dependencies
    app.dependency_overrides[sip.api.dependencies.get_rag_engine] = lambda: MockEngine()
    app.dependency_overrides[sip.api.dependencies.get_container] = lambda: MockContainerForStream()

    response = client.post("/api/chat/stream", json={"query": "How to run Docker?"}, headers=auth_header)
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "Streamed answer chunk" in response.text

    app.dependency_overrides.clear()

