"""服务启动后运行。只调用回环地址，使用新的合成任务编号。"""
from time import monotonic, sleep
from uuid import uuid4

import httpx


def check():
    with httpx.Client(base_url="http://127.0.0.1:8019", timeout=10, trust_env=False) as client:
        assert client.get("/health/ready").status_code == 200
        body = {"orders": ["A17", "T30", "P40", "A17"], "minute": 20}
        headers = {"Idempotency-Key": uuid4().hex}
        first = client.post("/tasks", headers=headers, json=body)
        assert first.status_code == 202
        job = first.json()
        second = client.post("/tasks", headers=headers, json=body)
        assert second.json()["task_id"] == job["task_id"]
        path = "/tasks/" + job["task_id"]
        assert client.get(path, headers={"x-demo-key": "demo-b"}).status_code == 404
        until = monotonic() + 75
        while monotonic() < until:
            result = client.get(path).raise_for_status().json()
            if result["status"] == "WAITING_APPROVAL":
                break
            assert result["status"] in {"QUEUED", "RUNNING"}, result["status"]
            sleep(0.25)
        else:
            raise TimeoutError("未到达复核状态，请检查 Worker")
        assert [r["status"] for r in result["results"]] == ["review", "unknown", "presale"]
        assert result["trace_id"] == job["trace_id"]
        approved = client.post(path + "/approve").raise_for_status().json()
        assert approved == client.post(path + "/approve").raise_for_status().json()
        assert approved["status"] == "SUCCEEDED" and len(approved["receipts"]) == 1
        print("API → Worker → 三单调查 → 审批通过，模拟回执 1 份")


if __name__ == "__main__":
    check()
