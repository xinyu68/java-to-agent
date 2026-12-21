"""用同一份合成支付事实对照本地决策和 Dify Workflow 的回包契约，无网络访问。"""
import json

import httpx

RESULTS = {"paid": "check_delivery", "unpaid": "finish_unpaid"}


def local(payment):
    return RESULTS.get(payment, "review")


# region consume
def workflow(client, actor, payment):
    body = {"inputs": {"payment": payment}, "response_mode": "blocking", "user": actor}
    response = client.post("/v1/workflows/run", json=body)
    response.raise_for_status()
    envelope = response.json()
    data = envelope["data"]
    run_id = envelope["workflow_run_id"]
    if data["status"] == "paused":
        return run_id, "waiting"
    if data["status"] != "succeeded":
        return run_id, "review"
    route = (data.get("outputs") or {}).get("route")
    if route != local(payment):
        return run_id, "review"
    return run_id, route
# endregion consume


def replay(request):
    assert request.url.path == "/v1/workflows/run"
    assert request.headers["Authorization"] == "Bearer offline"
    body = json.loads(request.content)
    assert body["response_mode"] == "blocking"
    assert body["user"] == "reader-7"
    # 这些是预置回包，不调用 local 生成预期值。
    outcomes = {
        "paid": ("succeeded", {"route": "check_delivery"}),
        "unpaid": ("succeeded", {"route": "finish_unpaid"}),
        "unknown": ("paused", {}),
        "timeout": ("failed", {}),
        "mismatch": ("succeeded", {"route": "check_delivery"}),
    }
    payment = body["inputs"]["payment"]
    status, outputs = outcomes[payment]
    return httpx.Response(200, json={
        "task_id": "task-" + payment, "workflow_run_id": "run-" + payment,
        "data": {"status": status, "outputs": outputs},
    })


def demo():
    with httpx.Client(base_url="https://demo.invalid", transport=httpx.MockTransport(replay),
                      headers={"Authorization": "Bearer offline"}, trust_env=False) as client:
        for status in ("paid", "unpaid", "unknown", "timeout", "mismatch"):
            run_id, route = workflow(client, "reader-7", status)
            print(run_id, local(status), route)


if __name__ == "__main__":
    demo()
