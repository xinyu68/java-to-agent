"""只传播 W3C 追踪头。应用显式持有 SDK，不修改宿主的全局设置。"""
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

wire = TraceContextTextMapPropagator()


def tracer(exporter=None):
    provider = TracerProvider(shutdown_on_exit=False)
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider.get_tracer("production-lab")


def trace_id(span):
    return format(span.get_span_context().trace_id, "032x")
