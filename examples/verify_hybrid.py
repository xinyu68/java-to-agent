"""PyCharm 运行。请先启动 BusinessApplication 和 main_hybrid.py。仅向教学服务写合成工单。"""
import asyncio
import os
from time import monotonic, sleep
from uuid import uuid4

import httpx

from hybrid.bridge import routed
from multi_case.bench import DEV, HOLDOUT, score
from multi_case.graph import Batch, build, run

JAVA = os.getenv("HYBRID_JAVA_URL", "http://127.0.0.1:8021")


def complete(api, path):
    end = monotonic() + 15
    while monotonic() < end:
        row = api.get(path).raise_for_status().json()
        if row["status"] not in ("QUEUED", "RUNNING"):
            return row
        sleep(0.1)
    raise TimeoutError("检查 Worker、Java 地址以及任务租约")


# region replay
def replay(api, path):
    before = api.get(path).raise_for_status().json()
    if before["status"] != "WAITING_APPROVAL":
        print(before["status"], "不能演练，未发起审批")
        return None
    lost = api.post(path + "/approve", headers={"X-Demo-Lose-Reply": "1"})
    assert lost.status_code == 504, lost.text
    pending = api.get(path).raise_for_status().json()
    assert pending["status"] == "APPROVING" and not pending["receipts"]
    assert api.post(path + "/cancel").status_code == 409
    final = api.post(path + "/approve").raise_for_status().json()
    assert final["status"] == "SUCCEEDED" and len(final["receipts"]) == 1
    again = api.post(path + "/approve").raise_for_status().json()
    assert again["receipts"] == final["receipts"]
    print("写入后中断 504 → APPROVING → SUCCEEDED，相同票号", final["receipts"][0])
    return final
# endregion replay


def investigate(api):
    trace = uuid4().hex
    headers = {"Idempotency-Key": uuid4().hex, "traceparent": f"00-{trace}-0123456789abcdef-01"}
    body = {"orders": ["A17", "T30", "P40", "A17"], "minute": 20}
    created = api.post("/tasks", json=body, headers=headers).raise_for_status()
    assert created.status_code == 202
    uid = created.json()["task_id"]
    assert created.json()["trace_id"] == created.headers["x-trace-id"] == trace
    path = f"/tasks/{uid}"
    assert api.post("/tasks", json=body, headers=headers).json()["task_id"] == uid
    assert api.post("/tasks", json=dict(body, minute=5), headers=headers).status_code == 409
    assert api.get(path, headers={"X-Demo-Key": "demo-b"}).status_code == 404
    events = api.get(path + "/events").raise_for_status().text
    assert "event: status" in events and uid in events
    row = complete(api, path)
    assert row["status"] == "WAITING_APPROVAL", row
    assert [r["status"] for r in row["results"]] == ["review", "unknown", "presale"]
    assert row["receipts"] == []
    print("调查", row["status"], "review unknown presale", "trace_id", trace)
    assert api.post(path + "/approve", headers={"X-Demo-Key": "demo-b"}).status_code == 404
    final = replay(api, path)
    assert final is not None
    other = api.post("/tasks", json=body, headers={"Idempotency-Key": uuid4().hex}).json()
    second = "/tasks/" + other["task_id"]
    assert api.post(second + "/cancel").json()["status"] == "CANCELLED"
    assert api.post(second + "/approve").status_code == 409
    print("取消后拒绝审批")


async def regression():
    async with routed("alice", JAVA) as a, routed("bob", JAVA) as b:
        graphs = {"alice": build(a), "bob": build(b)}
        for name, cases in [("开发", DEV), ("预留", HOLDOUT)]:
            for owner, minute, ids, expected in cases:
                batch = Batch(orders=ids.split(), minute=minute)
                rows = await run(graphs[owner], batch)
                assert score(rows, batch.orders, expected.split()) == (True, True), (ids, rows)
            print(f"{name} 状态与证据 {len(cases)}/{len(cases)}")


if __name__ == "__main__":
    with httpx.Client(base_url=JAVA, headers={"X-Demo-Key": "demo-a"},
                      timeout=10, trust_env=False) as api:
        investigate(api)
    asyncio.run(regression())
