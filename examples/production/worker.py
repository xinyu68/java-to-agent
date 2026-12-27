"""单 Worker 同时执行一批。按订单保存已核实结论，失败时从未完成订单继续。"""
import asyncio
import json

from mcp import Client

from mcp_workshop.server import make_server
from multi_case.team import inspect_order

from .gateway import Gateway, Limited
from .jobs import MAX_ATTEMPTS
from .telemetry import trace_id, tracer, wire


async def perform(store, cache, job, telemetry, *, after_save=None):
    ctx = wire.extract(job["carrier"])
    with telemetry.start_as_current_span("investigation", context=ctx) as span:
        span.set_attribute("task.attempt", job["attempt"])
        span.set_attribute("policy.version", job["version"])
        pick = Gateway(cache, job, span)
        results = list(job["results"])
        done = {r["order"] for r in results}
        async with Client(make_server(job["owner"])) as client:
            for index, order in enumerate(dict.fromkeys(job["body"]["orders"])):
                if order in done:
                    continue
                if not store.save(job):
                    return "LOST"
                with telemetry.start_as_current_span("inspect_order") as child:
                    child.set_attribute("batch.index", index)
                    # 调用预算小于租期。未保存的只读调用允许重放。
                    async with asyncio.timeout(15):
                        row = await inspect_order(client, order, job["body"]["minute"], "team", pick)
                    child.set_attribute("result.status", row["status"])
                    child.set_attribute("result.reads", sum("tool" in e for e in row["trace"]))
                results.append({"order": order, "status": row["status"], "facts": row["facts"]})
                if not store.save(job, results=results):
                    return "LOST"
                if after_save:
                    after_save(order)
        needs_review = any(row["status"] == "review" for row in results)
        status = "WAITING_APPROVAL" if needs_review else "SUCCEEDED"
        if not store.save(job, status=status):
            return "LOST"
        print(json.dumps({"trace_id": trace_id(span), "status": status,
                          "attempt": job["attempt"], "orders": len(results)}), flush=True)
        return status


async def tick(store, cache, telemetry=None, *, after_save=None):
    job = store.claim()
    if not job:
        return "IDLE"
    try:
        return await perform(store, cache, job, telemetry or tracer(), after_save=after_save)
    except Exception as exc:
        # MCP 的异步任务组可能在退出时包装异常。只将纯限流错误直接终止。
        if isinstance(exc, Limited) or (isinstance(exc, ExceptionGroup) and
                                        exc.split(Limited)[1] is None):
            return "FAILED" if store.save(job, status="FAILED") else "LOST"
        # 不把上游异常原文写到响应里。其他故障按租期退避，最多领取三次。
        print(json.dumps({"failure": type(exc).__name__, "attempt": job["attempt"]}), flush=True)
        if job["attempt"] >= MAX_ATTEMPTS:
            return "FAILED" if store.save(job, status="FAILED") else "LOST"
        return "RETRY"
