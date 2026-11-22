"""Standard tool implementations for the SIP Agent runtime."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sip.core.contracts.rag import Query
from sip.core.contracts.tools import Tool, ToolCall, ToolPermission
from sip.core.engine.orchestrator import AdaptiveRAGEngine
from sip.core.protocols.tools import ToolExecutor


class KnowledgeSearchExecutor(ToolExecutor):
    """Executes queries against the Adaptive RAG Engine."""

    def __init__(
        self,
        rag_engine: AdaptiveRAGEngine,
        default_expert_id: UUID | None = None,
    ) -> None:
        self.rag_engine = rag_engine
        self.default_expert_id = default_expert_id or uuid4()

    async def execute(self, tool_call: ToolCall) -> dict[str, object]:
        raw_query = str(tool_call.raw_input.get("query", "")).strip()
        raw_expert_id = tool_call.raw_input.get("expert_id")

        if raw_expert_id:
            try:
                expert_id = UUID(str(raw_expert_id))
            except ValueError:
                expert_id = self.default_expert_id
        else:
            expert_id = self.default_expert_id

        query = Query(id=uuid4(), text=raw_query, expert_id=expert_id)
        context, _assessment = await self.rag_engine.retrieve_context(query)

        evidence_items: list[dict[str, Any]] = []
        for item in context.evidence_items:
            evidence_items.append({
                "chunk_id": str(item.chunk_id),
                "title": item.knowledge_record.document.title or "",
                "url": item.knowledge_record.document.url or "",
                "text": item.knowledge_record.chunk.text,
                "score": float(item.reranker_score),
            })

        return {
            "evidence_count": len(evidence_items),
            "evidence": evidence_items,
        }


def create_knowledge_search_tool() -> Tool:
    """Build the Knowledge Search tool definition."""
    return Tool(
        id="knowledge_search",
        name="Knowledge Search",
        description="Search the SIP knowledge base for technical software documentation, guides, and API references.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to look up in the knowledge base.",
                },
                "expert_id": {
                    "type": "string",
                    "description": "Optional expert UUID to scope search.",
                },
            },
            "required": ["query"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "evidence_count": {"type": "integer"},
                "evidence": {"type": "array"},
            },
            "required": ["evidence_count", "evidence"],
        },
        required_permissions=frozenset([ToolPermission.KNOWLEDGE_READ]),
        is_active=True,
    )


class SystemInfoExecutor(ToolExecutor):
    """Executes system status and health inquiries."""

    async def execute(self, tool_call: ToolCall) -> dict[str, object]:
        return {
            "version": "0.1.0",
            "status": "healthy",
            "platform": "SIP Core",
        }


def create_system_info_tool() -> Tool:
    """Build the System Info tool definition."""
    return Tool(
        id="system_info",
        name="System Info",
        description="Get system status, version information, and runtime health.",
        input_schema={"type": "object"},
        output_schema={
            "type": "object",
            "properties": {
                "version": {"type": "string"},
                "status": {"type": "string"},
                "platform": {"type": "string"},
            },
            "required": ["version", "status", "platform"],
        },
        required_permissions=frozenset([ToolPermission.SYSTEM_READ]),
        is_active=True,
    )
