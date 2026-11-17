"""Tool domain unit tests."""

import pytest
from sip.core.contracts.tools import Tool, ToolCall, ToolStatus, ToolPermission
from sip.tools.services import BasicToolRegistry, BasicToolPermissionChecker, ToolOrchestrator
from sip.security.context import set_auth_context, reset_auth_context
from sip.security.auth import AuthResult, Role
import typing

class MockToolExecutor:
    def __init__(self, should_fail: bool = False, invalid_output: bool = False) -> None:
        self.should_fail = should_fail
        self.invalid_output = invalid_output
        self.call_count = 0

    async def execute(self, tool_call: ToolCall) -> dict[str, object]:
        self.call_count += 1
        if self.should_fail:
            raise RuntimeError("Simulation failure")
        if self.invalid_output:
            return {"bad_key": 123}
        return {"result": f"Executed {tool_call.raw_input.get('input_data')}"}

@pytest.fixture(autouse=True)
def auth_context() -> typing.Generator[None, None, None]:
    token = set_auth_context(AuthResult(authenticated=True, user_id="test_admin", role=Role.ADMIN))
    yield
    reset_auth_context(token)

@pytest.fixture
def registry() -> BasicToolRegistry:
    return BasicToolRegistry()

@pytest.fixture
def permission_checker() -> BasicToolPermissionChecker:
    return BasicToolPermissionChecker()

@pytest.fixture
def orchestrator(registry: BasicToolRegistry, permission_checker: BasicToolPermissionChecker) -> ToolOrchestrator:
    return ToolOrchestrator(registry, permission_checker)

def test_tool_permission_checker(permission_checker: BasicToolPermissionChecker) -> None:
    tool = Tool(
        id="test_tool",
        name="Test Tool",
        description="A test tool",
        required_permissions=frozenset([ToolPermission.KNOWLEDGE_READ])
    )
    
    assert permission_checker.check_permission(tool, frozenset([ToolPermission.KNOWLEDGE_READ, ToolPermission.LLM_CALL]))
    assert not permission_checker.check_permission(tool, frozenset([ToolPermission.LLM_CALL]))

@pytest.mark.asyncio
async def test_tool_orchestrator(orchestrator: ToolOrchestrator, registry: BasicToolRegistry) -> None:
    tool = Tool(
        id="test_tool",
        name="Test Tool",
        description="A test tool",
        input_schema={
            "type": "object",
            "properties": {"input_data": {"type": "string"}},
            "required": ["input_data"]
        },
        output_schema={
            "type": "object",
            "properties": {"result": {"type": "string"}},
            "required": ["result"]
        },
        required_permissions=frozenset([ToolPermission.KNOWLEDGE_READ])
    )
    
    registry.register(tool, MockToolExecutor())

    # 1. Success
    call = ToolCall(tool_id="test_tool", raw_input={"input_data": "data"})
    result = await orchestrator.execute(call, frozenset([ToolPermission.KNOWLEDGE_READ]))
    assert result.status == ToolStatus.SUCCESS
    assert result.output == {"result": "Executed data"}

    # 2. Permission Denied
    result = await orchestrator.execute(call, frozenset([ToolPermission.LLM_CALL]))
    assert result.status == ToolStatus.PERMISSION_DENIED

    # 3. Invalid Input
    call_bad_input = ToolCall(tool_id="test_tool", raw_input={"bad": 123})
    result = await orchestrator.execute(call_bad_input, frozenset([ToolPermission.KNOWLEDGE_READ]))
    assert result.status == ToolStatus.INPUT_INVALID

    # 4. Executor Failure
    registry.register(tool, MockToolExecutor(should_fail=True))
    result = await orchestrator.execute(call, frozenset([ToolPermission.KNOWLEDGE_READ]))
    assert result.status == ToolStatus.FAILURE

    # 5. Invalid Output
    registry.register(tool, MockToolExecutor(invalid_output=True))
    result = await orchestrator.execute(call, frozenset([ToolPermission.KNOWLEDGE_READ]))
    assert result.status == ToolStatus.OUTPUT_INVALID

@pytest.fixture
def dummy_tool() -> Tool:
    return Tool(
        id="test_tool",
        name="Test Tool",
        description="A test tool",
        input_schema={
            "type": "object",
            "properties": {"input_data": {"type": "string"}},
            "required": ["input_data"]
        },
        output_schema={
            "type": "object",
            "properties": {"result": {"type": "string"}},
            "required": ["result"]
        },
        required_permissions=frozenset([ToolPermission.KNOWLEDGE_READ])
    )

@pytest.mark.asyncio
async def test_tool_orchestrator_rejects_invalid_input_without_execution(
    orchestrator: ToolOrchestrator, registry: BasicToolRegistry, dummy_tool: Tool
) -> None:
    executor = MockToolExecutor()
    registry.register(dummy_tool, executor)

    call_bad_input = ToolCall(tool_id="test_tool", raw_input={"bad": 123})
    result = await orchestrator.execute(call_bad_input, frozenset([ToolPermission.KNOWLEDGE_READ]))

    assert result.status == ToolStatus.INPUT_INVALID
    assert executor.call_count == 0

@pytest.mark.asyncio
async def test_tool_orchestrator_accepts_valid_input(
    orchestrator: ToolOrchestrator, registry: BasicToolRegistry, dummy_tool: Tool
) -> None:
    executor = MockToolExecutor()
    registry.register(dummy_tool, executor)

    call_valid_input = ToolCall(tool_id="test_tool", raw_input={"input_data": "data"})
    result = await orchestrator.execute(call_valid_input, frozenset([ToolPermission.KNOWLEDGE_READ]))

    assert result.status == ToolStatus.SUCCESS
    assert executor.call_count == 1

@pytest.mark.asyncio
async def test_tool_orchestrator_rejects_invalid_output(
    orchestrator: ToolOrchestrator, registry: BasicToolRegistry, dummy_tool: Tool
) -> None:
    executor = MockToolExecutor(invalid_output=True)
    registry.register(dummy_tool, executor)

    call_valid_input = ToolCall(tool_id="test_tool", raw_input={"input_data": "data"})
    result = await orchestrator.execute(call_valid_input, frozenset([ToolPermission.KNOWLEDGE_READ]))

    assert executor.call_count == 1
    assert result.status == ToolStatus.OUTPUT_INVALID

@pytest.mark.asyncio
async def test_tool_orchestrator_accepts_valid_output(
    orchestrator: ToolOrchestrator, registry: BasicToolRegistry, dummy_tool: Tool
) -> None:
    executor = MockToolExecutor()
    registry.register(dummy_tool, executor)

    call_valid_input = ToolCall(tool_id="test_tool", raw_input={"input_data": "data"})
    result = await orchestrator.execute(call_valid_input, frozenset([ToolPermission.KNOWLEDGE_READ]))

    assert executor.call_count == 1
    assert result.status == ToolStatus.SUCCESS
    assert result.output == {"result": "Executed data"}

