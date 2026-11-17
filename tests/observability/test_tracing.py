"""Tests for observability subsystem (M9)."""

import pytest

from sip.observability.span import get_trace_emitter
from sip.observability.context import (
    get_trace_id, get_span_id,
    set_correlation_id, get_correlation_id
)
from sip.observability.metrics import get_metrics_collector

from typing import cast
from sip.observability.span import get_trace_emitter, MemorySpan

def test_span_lifecycle() -> None:
    emitter = get_trace_emitter()
    
    with emitter.start_span("root_span") as root_span:
        root = cast(MemorySpan, root_span)
        assert root.status == "ACTIVE"
        assert root.trace_id is not None
        assert root.span_id is not None
        assert get_trace_id() == root.trace_id
        assert get_span_id() == root.span_id
        
        with emitter.start_span("child_span") as child_span:
            child = cast(MemorySpan, child_span)
            assert child.trace_id == root.trace_id
            assert child.parent_span_id == root.span_id
            assert get_span_id() == child.span_id
            
        assert child.status == "COMPLETED"
        assert child.end_ns is not None
        # Context resets to parent
        assert get_span_id() == root.span_id
        
    assert root.status == "COMPLETED"
    assert get_trace_id() is None
    assert get_span_id() is None

def test_span_error() -> None:
    emitter = get_trace_emitter()
    
    try:
        with emitter.start_span("failing_span") as span_iface:
            span = cast(MemorySpan, span_iface)
            raise ValueError("Something went wrong")
    except ValueError:
        pass
        
    assert span.status == "FAILED"
    assert span.error is not None
    assert "Something went wrong" in span.error

def test_metrics_collector_generic() -> None:
    collector = get_metrics_collector()
    collector.inc_counter("test_event", {"status": "success"})
    collector.inc_counter("test_event", {"status": "success"})
    
    collector.record_histogram("test_latency", 150.0, {"endpoint": "/api"})
    collector.record_histogram("test_latency", 200.0, {"endpoint": "/api"})
    
    # Generic counters are private to the collector in this implementation but we can verify it doesn't crash
    # and they exist internally
    assert collector._generic_counters["test_event[status=success]"] == 2
    assert collector._generic_histograms["test_latency[endpoint=/api]"].count == 2
    assert collector._generic_histograms["test_latency[endpoint=/api]"].mean == 175.0

def test_context_propagation() -> None:
    token = set_correlation_id("corr-123")
    assert get_correlation_id() == "corr-123"
