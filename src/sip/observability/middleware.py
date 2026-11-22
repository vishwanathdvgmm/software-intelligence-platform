"""SIP Request Middleware — correlation IDs and request-level observability.

Provides a FastAPI middleware that:
1. Generates or extracts a ``request_id`` for every incoming request.
2. Binds it to the structlog context so all downstream log events carry it.
3. Records total request latency in the MetricsCollector.
4. Clears the context at the end of the request.

This is the glue between the Logs, Metrics, and Traces pillars.
"""

from __future__ import annotations

import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from sip.core.logging import bind_request_context, clear_request_context, get_logger
from sip.observability.metrics import get_metrics_collector
from sip.observability.span import get_trace_emitter

logger = get_logger(__name__)

_REQUEST_ID_HEADER = "X-Request-Id"

class ObservabilityMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware for per-request observability."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # 1. Extract or generate correlation ID
        request_id = request.headers.get(_REQUEST_ID_HEADER) or str(uuid.uuid4())

        bind_request_context(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )

        # Filter background polling and health probes to keep console logs clean and readable
        is_background_poll = request.url.path in (
            "/api/ingest/jobs",
            "/api/knowledge/stats",
            "/health",
            "/favicon.ico",
        )

        metrics = get_metrics_collector()
        metrics.inc_requests()
        start_ns = time.perf_counter_ns()

        if not is_background_poll:
            logger.info(
                f"\n>>> [{request.method}] {request.url.path} (request_id={request_id[:8]}...)",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
            )

        emitter = get_trace_emitter()
        status_code = 500
        try:
            with emitter.start_span("api_request", {"http.method": request.method, "http.path": request.url.path}):
                response = await call_next(request)
                status_code = response.status_code
                response.headers[_REQUEST_ID_HEADER] = request_id
                return response

        except Exception:
            metrics.inc_failures()
            logger.exception(
                f"\n!!! [{request.method}] {request.url.path} FAILED (request_id={request_id})",
                request_id=request_id,
            )
            raise

        finally:
            elapsed_ms = (time.perf_counter_ns() - start_ns) / 1_000_000
            metrics.record_total_latency(elapsed_ms)
            if not is_background_poll:
                logger.info(
                    f"<<< [{request.method}] {request.url.path} -> {status_code} ({elapsed_ms:.1f}ms)\n",
                    request_id=request_id,
                    latency_ms=round(elapsed_ms, 2),
                    status_code=status_code,
                )
            clear_request_context()
