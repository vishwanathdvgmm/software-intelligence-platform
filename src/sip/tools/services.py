"""Tool domain implementations — Phase 7."""

import logging
import time

import jsonschema

from sip.core.contracts.tools import Tool, ToolCall, ToolPermission, ToolResult, ToolStatus
from sip.core.protocols.tools import ToolExecutor as ExecutorProtocol
from sip.core.protocols.tools import ToolPermissionChecker, ToolRegistry
from sip.security.auth import _ROLE_HIERARCHY, Role
from sip.security.context import get_auth_context

logger = logging.getLogger(__name__)


class BasicToolRegistry:
    """Manages available tools."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._executors: dict[str, ExecutorProtocol] = {}

    def register(self, tool: Tool, executor: ExecutorProtocol) -> None:
        if tool.id in self._tools:
            logger.warning(f"Overwriting existing tool {tool.id}")
        self._tools[tool.id] = tool
        self._executors[tool.id] = executor

    def get_tool(self, tool_id: str) -> Tool | None:
        return self._tools.get(tool_id)

    def get_executor(self, tool_id: str) -> ExecutorProtocol | None:
        return self._executors.get(tool_id)

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())


class BasicToolPermissionChecker:
    """Checks if a tool call is permitted by evaluating identity context."""

    def check_permission(self, tool: Tool, granted_permissions: frozenset[ToolPermission]) -> bool:
        """Verify tool execution is authorized for current principal."""

        # M10: We augment base permission check with Role mapping
        auth = get_auth_context()
        if not auth or not auth.authenticated:
            logger.warning("Tool execution blocked: Unauthenticated")
            return False

        # In a real system, roles would map directly to ToolPermissions in a DB.
        # For this milestone MVP, we assert that certain tools require certain roles.
        # E.g. tools that modify data require DEVELOPER or higher
        # Assuming read tools vs write tools are differentiated by `ToolPermission` strings.

        # Base Check:
        if not tool.required_permissions.issubset(granted_permissions):
            return False

        # Role Check: Check arbitrary implicit permissions
        # If tool requires 'write' permission, verify DEVELOPER+
        user_level = _ROLE_HIERARCHY.get(auth.role, -1)

        write_permissions = {ToolPermission.KNOWLEDGE_WRITE, ToolPermission.EXPERT_WRITE}
        if not tool.required_permissions.isdisjoint(write_permissions):
            if user_level < _ROLE_HIERARCHY.get(Role.DEVELOPER, 99):
                logger.warning(f"Tool execution blocked: {auth.role} lacks write role")
                return False

        return True


class ToolOrchestrator:
    """Coordinates tool execution safely."""

    def __init__(
        self,
        registry: ToolRegistry,
        permission_checker: ToolPermissionChecker,
    ) -> None:
        self.registry = registry
        self.permission_checker = permission_checker

    async def execute_tool(
        self,
        tool_call: ToolCall,
        granted_permissions: frozenset[ToolPermission] | None = None,
    ) -> ToolResult:
        """Execute a tool call safely (alias for execute)."""
        permissions = (
            granted_permissions if isinstance(granted_permissions, frozenset) else frozenset()
        )
        return await self.execute(tool_call, permissions)

    async def execute(
        self, tool_call: ToolCall, granted_permissions: frozenset[ToolPermission]
    ) -> ToolResult:
        """Execute a tool call safely."""
        start_time = time.perf_counter()

        tool = self.registry.get_tool(tool_call.tool_id)
        if not tool:
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool_call.tool_id,
                status=ToolStatus.FAILURE,
                error_message=f"Tool not found: {tool_call.tool_id}",
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )

        if not tool.is_active:
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool.id,
                status=ToolStatus.FAILURE,
                error_message="Tool is disabled.",
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )

        # Check permissions
        if not self.permission_checker.check_permission(tool, granted_permissions):
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool.id,
                status=ToolStatus.PERMISSION_DENIED,
                error_message="Permission denied for this tool.",
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )

        # Validate input
        try:
            jsonschema.validate(instance=tool_call.raw_input, schema=tool.input_schema)
        except jsonschema.ValidationError as e:
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool.id,
                status=ToolStatus.INPUT_INVALID,
                error_message=f"Invalid input: {e.message}",
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )

        executor = self.registry.get_executor(tool.id)
        if not executor:
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool.id,
                status=ToolStatus.FAILURE,
                error_message="No executor bound to tool.",
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )

        # Execute
        try:
            output = await executor.execute(tool_call)

            # Validate output
            try:
                jsonschema.validate(instance=output, schema=tool.output_schema)
            except jsonschema.ValidationError as e:
                return ToolResult(
                    tool_call_id=tool_call.id,
                    tool_id=tool.id,
                    status=ToolStatus.OUTPUT_INVALID,
                    output=output,
                    error_message=f"Invalid output from tool: {e.message}",
                    latency_ms=(time.perf_counter() - start_time) * 1000,
                )

            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool.id,
                status=ToolStatus.SUCCESS,
                output=output,
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )

        except Exception as e:
            logger.error(f"Tool execution failed: {e}", exc_info=True)
            return ToolResult(
                tool_call_id=tool_call.id,
                tool_id=tool.id,
                status=ToolStatus.FAILURE,
                error_message=str(e),
                latency_ms=(time.perf_counter() - start_time) * 1000,
            )
