"""Span lifecycle and tracing."""

import time
import uuid
import contextvars
from types import TracebackType
from typing import Dict, Any, Optional, Type, Self

from sip.observability.interfaces import Span, TraceEmitter
from sip.observability.context import (
    get_trace_id, set_trace_id, reset_trace_id,
    get_span_id, set_span_id, reset_span_id,
    get_correlation_id
)
from sip.core.logging import get_logger

logger = get_logger(__name__)

class MemorySpan:
    """In-memory representation of an active span."""
    
    def __init__(self, name: str, attributes: Optional[Dict[str, Any]] = None) -> None:
        self.name = name
        self.attributes = attributes or {}
        
        self.trace_id = get_trace_id()
        if not self.trace_id:
            self.trace_id = str(uuid.uuid4())
            
        self.parent_span_id = get_span_id()
        self.span_id = str(uuid.uuid4())
        
        self.start_ns = time.perf_counter_ns()
        self.end_ns: Optional[int] = None
        self.status = "ACTIVE"
        self.error: Optional[str] = None
        
        self._trace_token: Optional[contextvars.Token[Optional[str]]] = None
        self._span_token: Optional[contextvars.Token[Optional[str]]] = None

    def __enter__(self) -> Self:
        # Context propagation
        if self.trace_id and get_trace_id() != self.trace_id:
            self._trace_token = set_trace_id(self.trace_id)
        self._span_token = set_span_id(self.span_id)
        
        logger.info(
            "span.started",
            span_name=self.name,
            trace_id=self.trace_id,
            span_id=self.span_id,
            parent_span_id=self.parent_span_id,
            **self.attributes
        )
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_val: Optional[BaseException],
        exc_tb: Optional[TracebackType],
    ) -> None:
        if exc_val and isinstance(exc_val, Exception):
            self.record_error(exc_val)
        self.end()

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def record_error(self, error: Exception) -> None:
        self.status = "FAILED"
        self.error = str(error)
        logger.error(
            "span.error",
            span_name=self.name,
            trace_id=self.trace_id,
            span_id=self.span_id,
            error=str(error)
        )

    def end(self) -> None:
        if self.end_ns is not None:
            return  # Already ended
            
        self.end_ns = time.perf_counter_ns()
        if self.status == "ACTIVE":
            self.status = "COMPLETED"
            
        duration_ms = (self.end_ns - self.start_ns) / 1_000_000
        
        logger.info(
            "span.ended",
            span_name=self.name,
            trace_id=self.trace_id,
            span_id=self.span_id,
            status=self.status,
            duration_ms=round(duration_ms, 2)
        )
        
        # Reset context
        if self._span_token:
            reset_span_id(self._span_token)
        if self._trace_token:
            reset_trace_id(self._trace_token)

class DefaultTraceEmitter:
    """Default trace emitter using MemorySpan."""
    
    def start_span(self, name: str, attributes: Optional[Dict[str, Any]] = None) -> Span:
        return MemorySpan(name, attributes)

_emitter = DefaultTraceEmitter()

def get_trace_emitter() -> TraceEmitter:
    return _emitter
