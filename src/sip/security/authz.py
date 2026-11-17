"""Authorization and Policy Enforcement — Phase 10 §10.6."""

from typing import Optional

from sip.security.auth import Role, AuthResult, _ROLE_HIERARCHY
from sip.security.context import get_auth_context
from sip.core.errors import SIPError
from sip.core.logging import get_logger

logger = get_logger(__name__)

class AuthorizationError(SIPError):
    """Raised when an action is unauthorized."""
    pass

class PolicyEnforcer:
    """Centralized policy engine for checking roles and permissions."""
    
    @staticmethod
    def authorize(required_role: Role) -> AuthResult:
        """Enforce that the current context identity has the required role."""
        auth = get_auth_context()
        if not auth or not auth.authenticated:
            logger.warning("authz.denied", reason="unauthenticated", required_role=required_role)
            raise AuthorizationError("User is not authenticated")
            
        user_level = _ROLE_HIERARCHY.get(auth.role, -1)
        required_level = _ROLE_HIERARCHY.get(required_role, 99)
        
        if user_level < required_level:
            logger.warning(
                "authz.denied",
                reason="insufficient_role",
                user_id=auth.user_id,
                user_role=auth.role,
                required_role=required_role
            )
            raise AuthorizationError(f"User role {auth.role} does not meet required role {required_role}")
            
        logger.info(
            "authz.allowed",
            user_id=auth.user_id,
            user_role=auth.role,
            required_role=required_role
        )
        return auth

def authorize(required_role: Role) -> AuthResult:
    """Convenience method to enforce policy."""
    return PolicyEnforcer.authorize(required_role)
