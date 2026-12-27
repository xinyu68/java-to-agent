"""进程内用两个 TracerProvider 模拟两个独立服务，通过 W3C 请求头传递父上下文。"""
from opentelemetry import context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator


def service(sink, name):
    provider = TracerProvider(shutdown_on_exit=False)
    provider.add_span_processor(SimpleSpanProcessor(sink))
    return provider.get_tracer(name)


def demo(*, propagate=True):
    sink = InMemorySpanExporter()
    api, worker = service(sink, "api"), service(sink, "worker")
    wire = TraceContextTextMapPropagator()
    headers = {}
    with api.start_as_current_span("submit"):
        if propagate:
            wire.inject(headers)
    remote = wire.extract(headers, context=context.Context())
    with worker.start_as_current_span("run", context=remote):
        with worker.start_as_current_span("delivery") as span:
            span.set_attribute("result.status", "unknown")
    spans = sink.get_finished_spans()
    submit, = [s for s in spans if s.name == "submit"]
    run, = [s for s in spans if s.name == "run"]
    delivery, = [s for s in spans if s.name == "delivery"]
    print("已注入", "traceparent" in headers)
    print("链路数", len({s.context.trace_id for s in spans}))
    print("父子关系", run.parent is not None and run.parent.span_id == submit.context.span_id)
    print("业务结论", delivery.attributes["result.status"])


if __name__ == "__main__":
    demo()
    demo(propagate=False)
