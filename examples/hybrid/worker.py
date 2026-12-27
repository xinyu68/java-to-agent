"""一单一次调用 LangGraph，订单间持久化。保留第九篇的租约和恢复边界。"""
import asyncio
import json

from multi_case.graph import Batch, build, run
from production.jobs import MAX_ATTEMPTS
from production.telemetry import trace_id, wire

from .bridge import routed


async def tick(store, java, telemetry, *, after_save=None):
    job = store.claim()
    if not job:
        return "IDLE"
    ctx = wire.extract(job["carrier"])
    with telemetry.start_as_current_span("investigation", context=ctx) as span:
        span.set_attribute("task.attempt", job["attempt"])
        results = list(job["results"])
        seen = {r["order"] for r in results}
        try:
            async with routed(job["owner"], java) as tools:
                graph = build(tools)
                for index, order in enumerate(dict.fromkeys(job["body"]["orders"])):
                    if order in seen:
                        continue
                    if not store.save(job):
                        return "LOST"
                    batch = Batch(orders=[order], minute=job["body"]["minute"])
                    with telemetry.start_as_current_span("inspect_order") as child:
                        child.set_attribute("batch.index", index)
                        async with asyncio.timeout(15):
                            row, = await run(graph, batch)
                        child.set_attribute("result.status", row["status"])
                    results.append({k: row[k] for k in ("order", "status", "facts")})
                    if not store.save(job, results=results):
                        return "LOST"
                    if after_save:
                        after_save(order)
            review = any(r["status"] == "review" for r in results)
            status = "WAITING_APPROVAL" if review else "SUCCEEDED"
        except Exception as exc:
            print("worker failure", type(exc).__name__, trace_id(span), flush=True)
            if job["attempt"] < MAX_ATTEMPTS:
                return "RETRY"
            status = "FAILED"
        if not store.save(job, status=status):
            return "LOST"
        print(json.dumps({"trace_id": trace_id(span), "status": status,
                          "attempt": job["attempt"]}), flush=True)
        return status
