"""导出无随机标识、无耗时的教学快照。默认只打印，网站不向后端发请求。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from agent.api import make_app
from agent.bench import compare


def snapshot():
    rows = []
    with TemporaryDirectory() as temp, TestClient(make_app(Path(temp) / "demo.db")) as client:
        for case, runs in compare():
            owner, order, minute, expected = case[:4]
            headers = {"X-Demo-Key": "demo-a" if owner == "alice" else "demo-b"}
            task = client.post("/agent/tasks", headers=headers,
                               json={"order": order, "minute": minute}).json()
            assert task["status"] == expected
            path = "/agent/tasks/" + task["id"]
            row = dict(user=owner, order=order, minute=minute, status=expected,
                       answer=task["answer"], facts=task["evidence"], paths=[r.calls for r in runs])
            events = client.get(path + "/trace", headers=headers).json()
            row["trace"] = [{k: v for k, v in e.items() if k != "ms"} for e in events]
            if expected == "review":
                replies = []
                for _ in range(2):
                    r = client.post(path + "/resume", json={"decision": "approve"})
                    replies.append([r.status_code, r.json().get("status", "conflict")])
                row["approvals"] = replies
            rows.append(row)
    return rows


if __name__ == "__main__":
    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
