"""Identity propagation — Phase 10 §10.8."""

import contextvars
from typing import Optional

from sip.security.auth import AuthResult

_auth_context_var: contextvars.ContextVar[Optional[AuthResult]] = contextvars.ContextVar(
    "auth_context", default=None
)

def set_auth_context(auth: AuthResult) -> contextvars.Token[Optional[AuthResult]]:
    """Set the authenticated identity for the current async context."""
    return _auth_context_var.set(auth)

def get_auth_context() -> Optional[AuthResult]:
    """Get the authenticated identity from the current async context."""
    return _auth_context_var.get()

def reset_auth_context(token: contextvars.Token[Optional[AuthResult]]) -> None:
    """Reset the authenticated identity."""
    _auth_context_var.reset(token)
