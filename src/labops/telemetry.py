from contextlib import contextmanager
from time import perf_counter
from uuid import uuid4
from datetime import datetime, timezone
import os
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor


def setup_telemetry():
    provider = TracerProvider(resource=Resource.create({"service.name": "labops"}))
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if os.getenv("LABOPS_TRACE_EXPORTER") == "cloudtrace":
        from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter
        provider.add_span_processor(BatchSpanProcessor(CloudTraceSpanExporter(project_id=os.environ["GOOGLE_CLOUD_PROJECT"])))
    elif endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    # Explicit provider avoids changing the host process's global provider in tests.
    return provider.get_tracer("labops", "0.1.0"), provider


class InvestigationTrace:
    MAX_EVENTS = 256

    def __init__(self, tracer, lab_id, mode, trace_id=None, event_sink=None):
        self.tracer = tracer
        self.id = trace_id or str(uuid4())
        self.lab_id = lab_id
        self.mode = mode
        self.records = []
        self.events = []
        self.started = perf_counter()
        self.event_sink = event_sink

    def emit(self, kind, **data):
        if len(self.events) >= self.MAX_EVENTS:
            return
        if len(self.events) == self.MAX_EVENTS - 1:
            kind, data = "activity.truncated", {"message": "Activity history reached its display limit."}
        event = {"id": len(self.events) + 1, "type": kind, "trace_id": self.id,
            "at": datetime.now(timezone.utc).isoformat(), "elapsed_ms": round((perf_counter()-self.started)*1000, 1), "data": data}
        self.events.append(event)
        if self.event_sink:
            try:
                self.event_sink(event)
            except Exception:
                # Display delivery must not change the authoritative business operation.
                self.event_sink = None

    @contextmanager
    def span(self, name, **attributes):
        started = perf_counter()
        attrs = {"labops.trace_id": self.id, "labops.lab_id": self.lab_id, "labops.mode": self.mode, **attributes}
        operation_id, failed = str(uuid4()), False
        self.emit("operation.started", operation_id=operation_id, name=name,
            model=attributes.get("gen_ai.request.model"))
        with self.tracer.start_as_current_span(name) as span:
            try:
                yield attrs
            except Exception as exc:
                failed = True
                attrs["error.type"] = type(exc).__name__
                if isinstance(getattr(exc, "code", None), int):
                    attrs["error.code"] = exc.code
                span.record_exception(exc)
                raise
            finally:
                for key, value in attrs.items():
                    if value is not None and isinstance(value, (str, bool, int, float)):
                        span.set_attribute(key, value)
                self.records.append({"name": name, "duration_ms": round((perf_counter() - started) * 1000, 3), "attributes": attrs})
                public = {key: value for key, value in attrs.items() if key.startswith("gen_ai.usage.") or key in {
                    "gen_ai.request.model", "labops.ttft_ms", "labops.estimated_model_cost_usd", "labops.tool_origin", "error.type", "error.code"}}
                self.emit("operation.failed" if failed else "operation.completed", operation_id=operation_id,
                    name=name, duration_ms=self.records[-1]["duration_ms"], metrics=public)
