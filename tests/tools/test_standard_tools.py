"""Tests for standard agent tools."""

from collections.abc import Iterator
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from sip.core.contracts.knowledge import (
    AuthorityLevel,
    Chunk,
    ChunkType,
    Document,
    DocumentType,
    DocumentVersion,
    KnowledgeRecord,
    Software,
    SoftwareVersion,
    Source,
    SourceType,
)
from sip.core.contracts.rag import Context, Evidence, EvidenceSufficiency, EvidenceSufficiencyAssessment
from sip.core.contracts.tools import ToolCall, ToolPermission, ToolStatus
from sip.security.auth import AuthResult, Role
from sip.security.context import reset_auth_context, set_auth_context
from sip.tools.services import BasicToolPermissionChecker, BasicToolRegistry, ToolOrchestrator
from sip.tools.standard_tools import (
    KnowledgeSearchExecutor,
    SystemInfoExecutor,
    create_knowledge_search_tool,
    create_system_info_tool,
)


@pytest.fixture(autouse=True)
def setup_auth_context() -> Iterator[None]:
    auth = AuthResult(authenticated=True, user_id="admin_user", role=Role.ADMIN)
    token = set_auth_context(auth)
    yield
    reset_auth_context(token)


@pytest.mark.asyncio
async def test_knowledge_search_tool_execution() -> None:
    rag_engine = MagicMock()

    doc_id = uuid4()
    ver_id = uuid4()
    soft_id = uuid4()
    src_id = uuid4()
    chunk_id = uuid4()

    record = KnowledgeRecord(
        document=Document(
            software_id=soft_id,
            source_id=src_id,
            document_type=DocumentType.GUIDE,
            url="https://docs.example.com",
        ),  # type: ignore
        document_version=DocumentVersion(
            document_id=doc_id,
            content_hash="a" * 64,
            version_number=1,
        ),
        source=Source(
            software_id=soft_id,
            source_type=SourceType.OFFICIAL_DOCS,
            url="https://docs.example.com",
            uri="https://docs.example.com",
        ),  # type: ignore
        software=Software(slug="test", name="TestLib", description=""),
        software_version=SoftwareVersion(software_id=soft_id, version_name="1.0", version_string="1.0"),
        chunk=Chunk(
            source_id=src_id,
            chunk_type=ChunkType.TEXT,
            text="FastAPI makes building APIs fast and intuitive.",
            token_count=7,
            document_id=doc_id,
            document_version_id=ver_id,
            software_id=soft_id,
            source_type=SourceType.OFFICIAL_DOCS,
            authority_level=AuthorityLevel.OFFICIAL,
            content_hash="a" * 64,
            position_in_section=1,
            position_in_document=1,
        ),
    )

    evidence = Evidence(
        chunk_id=chunk_id,
        knowledge_record=record,
        reranker_score=9.2,
        rank=1,
    )
    context = Context(
        query_id=uuid4(),
        evidence_items=(evidence,),
        token_count=7,
        rendered_text=record.chunk.text,
    )
    assessment = EvidenceSufficiencyAssessment(
        query_id=uuid4(),
        sufficiency=EvidenceSufficiency.SUFFICIENT,
        confidence=0.95,
    )

    rag_engine.retrieve_context = AsyncMock(return_value=(context, assessment))

    tool = create_knowledge_search_tool()
    executor = KnowledgeSearchExecutor(rag_engine=rag_engine)

    registry = BasicToolRegistry()
    registry.register(tool, executor)

    checker = BasicToolPermissionChecker()
    orchestrator = ToolOrchestrator(registry, checker)

    call = ToolCall(tool_id="knowledge_search", raw_input={"query": "How fast is FastAPI?"})
    result = await orchestrator.execute(call, frozenset([ToolPermission.KNOWLEDGE_READ]))

    assert result.status == ToolStatus.SUCCESS
    assert isinstance(result.output, dict)
    output = cast(dict[str, Any], result.output)
    assert output["evidence_count"] == 1
    assert output["evidence"][0]["text"] == "FastAPI makes building APIs fast and intuitive."
    assert output["evidence"][0]["score"] == 9.2


@pytest.mark.asyncio
async def test_system_info_tool_execution() -> None:
    tool = create_system_info_tool()
    executor = SystemInfoExecutor()

    registry = BasicToolRegistry()
    registry.register(tool, executor)

    checker = BasicToolPermissionChecker()
    orchestrator = ToolOrchestrator(registry, checker)

    call = ToolCall(tool_id="system_info", raw_input={})
    result = await orchestrator.execute(call, frozenset([ToolPermission.SYSTEM_READ]))

    assert result.status == ToolStatus.SUCCESS
    assert result.output == {
        "version": "0.1.0",
        "status": "healthy",
        "platform": "SIP Core",
    }
