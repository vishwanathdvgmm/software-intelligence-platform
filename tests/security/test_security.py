"""Tests for security subsystems (M10)."""

import pytest

from sip.security.auth import APIKeyAuth, Role, AuthResult
from sip.security.authz import authorize, AuthorizationError
from sip.security.context import set_auth_context, get_auth_context, reset_auth_context
from sip.security.secrets import get_secret_manager

def test_authentication_valid_invalid() -> None:
    auth_provider = APIKeyAuth()
    auth_provider.register_key("secret_key_123", "user_1", Role.DEVELOPER)
    
    # Valid
    result = auth_provider.authenticate("secret_key_123")
    assert result.authenticated is True
    assert result.user_id == "user_1"
    assert result.role == Role.DEVELOPER
    
    # Invalid
    result_invalid = auth_provider.authenticate("wrong_key")
    assert result_invalid.authenticated is False

def test_authorization_policy() -> None:
    auth_result = AuthResult(authenticated=True, user_id="u1", role=Role.ANALYST)
    token = set_auth_context(auth_result)
    
    try:
        # Should pass
        authorize(Role.VIEWER)
        authorize(Role.ANALYST)
        
        # Should fail
        with pytest.raises(AuthorizationError):
            authorize(Role.DEVELOPER)
    finally:
        reset_auth_context(token)

def test_unauthenticated_authorization() -> None:
    token = set_auth_context(AuthResult(authenticated=False))
    try:
        with pytest.raises(AuthorizationError):
            authorize(Role.VIEWER)
    finally:
        reset_auth_context(token)

def test_secrets_manager() -> None:
    import os
    os.environ["TEST_SECRET_KEY"] = "value123"
    manager = get_secret_manager()
    assert manager.get_secret("TEST_SECRET_KEY") == "value123"
    assert manager.get_secret("NONEXISTENT") is None

def test_tool_permission_checker() -> None:
    from sip.tools.services import BasicToolPermissionChecker
    from sip.core.contracts.tools import Tool, ToolPermission
    
    class DummyTool(Tool):
        id: str = "test.write"
        name: str = "Test Write"
        description: str = "Testing"
        required_permissions: frozenset[ToolPermission] = frozenset([ToolPermission.KNOWLEDGE_WRITE])
        input_schema: dict[str, object] = {}
        output_schema: dict[str, object] = {}
        is_active: bool = True
        
    tool = DummyTool()
    checker = BasicToolPermissionChecker()
    granted = frozenset([ToolPermission.KNOWLEDGE_WRITE])
    
    # Unauthenticated -> block
    assert checker.check_permission(tool, granted) is False
    
    # Authenticated, but Analyst (Lacks DEVELOPER level) -> block
    token1 = set_auth_context(AuthResult(authenticated=True, user_id="u1", role=Role.ANALYST))
    try:
        assert checker.check_permission(tool, granted) is False
    finally:
        reset_auth_context(token1)
        
    # Authenticated, Admin (Has DEVELOPER+ level) -> pass
    token2 = set_auth_context(AuthResult(authenticated=True, user_id="u2", role=Role.ADMIN))
    try:
        assert checker.check_permission(tool, granted) is True
    finally:
        reset_auth_context(token2)
