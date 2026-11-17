"""Execution context propagation for observability."""

import contextvars
from typing import Optional

_trace_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("trace_id", default=None)
_span_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("span_id", default=None)
_correlation_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("correlation_id", default=None)
_execution_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("execution_id", default=None)

def set_trace_id(trace_id: str) -> contextvars.Token[Optional[str]]:
    return _trace_id_var.set(trace_id)

def get_trace_id() -> Optional[str]:
    return _trace_id_var.get()

def reset_trace_id(token: contextvars.Token[Optional[str]]) -> None:
    _trace_id_var.reset(token)

def set_span_id(span_id: str) -> contextvars.Token[Optional[str]]:
    return _span_id_var.set(span_id)

def get_span_id() -> Optional[str]:
    return _span_id_var.get()

def reset_span_id(token: contextvars.Token[Optional[str]]) -> None:
    _span_id_var.reset(token)

def set_correlation_id(correlation_id: str) -> contextvars.Token[Optional[str]]:
    return _correlation_id_var.set(correlation_id)

def get_correlation_id() -> Optional[str]:
    return _correlation_id_var.get()

def reset_correlation_id(token: contextvars.Token[Optional[str]]) -> None:
    _correlation_id_var.reset(token)

def set_execution_id(execution_id: str) -> contextvars.Token[Optional[str]]:
    return _execution_id_var.set(execution_id)

def get_execution_id() -> Optional[str]:
    return _execution_id_var.get()

def reset_execution_id(token: contextvars.Token[Optional[str]]) -> None:
    _execution_id_var.reset(token)
