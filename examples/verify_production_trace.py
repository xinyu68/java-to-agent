"""把 API 与两次独立 Worker 的追踪片段写到临时目录，按 trace_id 查询。"""
import asyncio
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fakeredis import FakeRedis
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

from production.api import create_app
from production.jobs import LEASE, Store
from production.telemetry import tracer
from production.worker import tick
from production_labs.p19_llmops import Feedback, feedback

BODY = {"orders": ["A17", "T30", "P40"], "minute": 20}


# region export
class Journal(SpanExporter):
    """每个进程单独一份文件，不导出请求体、身份、异常文本或用户输入。"""
    def __init__(self, path):
        self.path = path

    def export(self, spans):
        with self.path.open("a", encoding="utf8") as stream:
            for span in spans:
                record = {
                    "trace": format(span.context.trace_id, "032x"),
                    "id": format(span.context.span_id, "016x"),
                    "parent": format(span.parent.span_id, "016x") if span.parent else None,
                    "name": span.name,
                    "attempt": span.attributes.get("task.attempt"),
                    "index": span.attributes.get("batch.index"),
                    "status": span.attributes.get("result.status"),
                    "duration_ms": (span.end_time - span.start_time) / 1_000_000,
                }
                stream.write(json.dumps(record) + "\n")
        return SpanExportResult.SUCCESS
# endregion export


def database(root):
    return "sqlite:///" + (root / "jobs.db").as_posix()


def worker(root, attempt, java):
    def interrupt(order):
        if attempt == 1 and order == "A17":
            raise ConnectionError("保存首笔后中断")

    now = 1000 + (attempt - 1) * (LEASE + 1)
    store = Store(database(root), clock=lambda: now)
    telemetry = tracer(Journal(root / f"worker-{attempt}.jsonl"))
    try:
        if java:
            from hybrid.worker import tick as hybrid_tick
            result = asyncio.run(hybrid_tick(store, java, telemetry, after_save=interrupt))
        else:
            with FakeRedis(decode_responses=True) as cache:
                result = asyncio.run(tick(store, cache, telemetry, after_save=interrupt))
        assert result == ("RETRY" if attempt == 1 else "WAITING_APPROVAL")
    finally:
        store.engine.dispose()


# region find
def timeline(root, trace):
    spans = []
    for path in root.glob("*.jsonl"):
        for line in path.read_text("utf8").splitlines():
            span = json.loads(line)
            if span["trace"] == trace:
                spans.append(span)
    submit, = [s for s in spans if s["name"] == "submit"]
    runs = [s for s in spans if s["name"] == "investigation"]
    calls = [s for s in spans if s["name"] == "inspect_order"]
    assert len(runs) == 2 and len({s["id"] for s in runs}) == 2
    assert all(s["parent"] == submit["id"] for s in runs)
    parents = {s["id"]: s["attempt"] for s in runs}
    return sorted((parents[c["parent"]], c["index"], c["status"]) for c in calls)
# endregion find


def recover(root, store, job, java=""):
    for attempt in (1, 2):
        subprocess.run([sys.executable, "-B", __file__, str(root), str(attempt), java],
                       check=True, timeout=60)
        if attempt == 1:
            assert store.claim() is None  # 宿主的实验时钟尚在首次租约内
    rows = store.get("alice", job["task_id"])["results"]
    events = timeline(root, job["trace_id"])
    assert events == [(1, 0, "review"), (2, 1, "unknown"), (2, 2, "presale")]
    for attempt, index, status in events:
        print("尝试", attempt, "批内序号", index, status)
    assert rows[1]["order"] == "T30" and rows[1]["facts"]["query_delivery"] == "timeout"
    return feedback(Feedback("T30", job["trace_id"], rows[1]["status"]))


def verify(root):
    store = Store(database(root), clock=lambda: 1000)
    try:
        store.setup()
        with TestClient(create_app(store, telemetry=tracer(Journal(root / "api.jsonl")))) as api:
            created = api.post("/tasks", headers={"Idempotency-Key": "trace"}, json=BODY)
            return recover(root, store, created.raise_for_status().json())
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) == 4:
        worker(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
    else:
        with TemporaryDirectory() as folder:
            verify(Path(folder))
