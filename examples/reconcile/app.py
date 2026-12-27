"""本机单用户工作台。只给固定课堂身份提供合成数据。"""

import json
import threading
from datetime import date
from pathlib import Path
from queue import Queue
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from opentelemetry.sdk.trace import TracerProvider
from pydantic import BaseModel, ConfigDict, Field

from . import agent, evaluate, java, ledger, rules

UI = Path(__file__).parent / "ui"
TRACE = TracerProvider().get_tracer("reconcile")
TIME = r"^(?:[01]\d|2[0-3]):[0-5]\d$"


class Inquiry(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    order: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,39}$")
    at: str = Field(default="10:05", pattern=TIME)
    mode: Literal["rules", "workflow", "agent"] = "agent"
    question: str = Field(default="", max_length=500)
    fault: Literal["", "model", "invalid", "timeout"] = ""


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(min_length=1, max_length=300)


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str
    title: str
    text: str
    start: date
    end: date | None = None


def create_app(db: Path, *, java_url="", live=False, use_mcp=False) -> FastAPI:
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    ledger.seed(db)
    lock = threading.Lock()
    version = java.publish(db) if java_url else ""
    api = FastAPI(title="ReconcileAI", version="1.0")
    api.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )

    @api.middleware("http")
    async def local_only(request, call_next):
        origin = request.headers.get("origin")
        if (
            request.method == "POST"
            and origin
            and origin != f"http://{request.headers.get('host')}"
        ):
            return JSONResponse({"detail": "请从本机工作台操作"}, 403)
        return await call_next(request)

    @api.exception_handler(ValueError)
    async def bad_value(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @api.exception_handler(LookupError)
    async def absent(request, exc):
        return JSONResponse({"detail": "任务不存在"}, status_code=404)

    @api.get("/")
    def index():
        return FileResponse(UI / "index.html")

    @api.get("/static/vue.global.prod.js")
    def vue():
        vue_path = UI / "vue.global.prod.js"
        if not vue_path.is_file():
            vue_path = UI.parents[2] / "node_modules/vue/dist/vue.global.prod.js"
        return FileResponse(vue_path, media_type="application/javascript")

    api.mount("/static", StaticFiles(directory=UI), name="static")

    @api.get("/api/health")
    def health():
        return {"business": "java" if java_url else "sqlite", "live": live, "mcp": use_mcp}

    # region query
    @api.get("/api/batch")
    def batch(
        at: str = "10:20",
        status: str = "",
        offset: int = Query(0, ge=0),
        limit: int = Query(1000, ge=1, le=1000),
        review_only: bool = False,
    ):
        items = ledger.batch(db, at)
        if status:
            items = [item for item in items if item["status"] == status]
        if review_only:
            items = [item for item in items if item["review"]]
        return items[offset : offset + limit]

    @api.get("/api/rows")
    def rows(order_id: str | None = None, at: str = "10:20"):
        return ledger.rows(db, order_id, at)

    # endregion query

    @api.post("/api/import")
    def upload(file: UploadFile):
        nonlocal version
        body = file.file.read(1_048_577)
        if len(body) > 1_048_576:
            raise HTTPException(413, "教学 CSV 最大 1 MiB")
        with lock:
            stats = ledger.import_csv(db, body.decode("utf-8-sig"))
            if java_url:
                version = ""
                version = java.publish(db)
            return stats

    @api.get("/api/rules")
    def search(
        q: str = Query("", max_length=500),
        day: date = date(2026, 3, 1),
        mode: Literal["bm25", "vector", "hybrid", "rerank"] = "rerank",
    ):
        return rules.search(q, day=day.isoformat(), mode=mode, k=3 if q else 100, db=db)

    @api.post("/api/rules")
    def add(item: Document):
        with lock:
            rules.put_rule(db, item.model_dump(mode="json", exclude_none=True))
        return {"id": item.id}

    # region run
    def run(form, callback=None):
        with lock, TRACE.start_as_current_span("investigate") as span:
            span.set_attribute("investigation.mode", form.mode)
            if java_url and not version:
                raise ValueError("快照发布未完成，请重新导入或重启")
            task_id = uuid4().hex
            diagnostics = []
            if form.fault == "timeout":
                diagnostics.append("simulation:timeout")
            service = None
            if java_url:
                service = java.reader(java_url, version, task_id=task_id, record=diagnostics.append)
            if use_mcp:
                service = java.via_mcp(db, service, record=diagnostics.append)

            def on_step(text):
                if callback:
                    callback({"task_id": task_id, "step": text})

            result = agent.investigate(
                db, **form.model_dump(), business=service, live=live, on_step=on_step,
                _task_id=task_id, trace_id=format(span.get_span_context().trace_id, "032x"),
                diagnostics=diagnostics,
            )
            span.set_attribute("investigation.status", result["status"])
            return result

    # endregion run

    @api.post("/api/investigate")
    def investigate(form: Inquiry):
        return run(form)

    # region stream
    @api.post("/api/stream")
    def stream(form: Inquiry):
        events = Queue()

        def work():
            try:
                result = run(form, events.put)
                events.put({"result": result})
            except Exception:
                events.put({"error": "排查未完成，请检查数据与依赖后查看任务记录"})
            finally:
                events.put(None)

        def lines():
            threading.Thread(target=work, daemon=True).start()
            for event in iter(events.get, None):
                yield json.dumps(event, ensure_ascii=False) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson")

    # endregion stream

    @api.get("/api/tasks")
    def tasks():
        return agent.tasks(db)

    @api.post("/api/tasks/{task_id}/resume")
    def resume(task_id: str, form: Review):
        with lock:
            return agent.resume(db, task_id, form.note)

    @api.get("/api/tasks/{task_id}/export")
    def export(task_id: str):
        task = agent.detail(db, task_id)
        return Response(
            json.dumps(task, ensure_ascii=False, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="report.json"'},
        )

    @api.post("/api/evaluate")
    def compare(split: Literal["dev", "holdout"] = "dev"):
        with lock:
            return evaluate.run(split)

    return api
