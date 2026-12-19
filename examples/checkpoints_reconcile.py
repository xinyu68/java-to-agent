"""PyCharm 选择本文件，按需修改 STOP_AFTER (1..8)，每次重建临时教学环境。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from reconcile import agent, evaluate, ledger, rules
from reconcile.app import create_app

STOP_AFTER = 8


def decision():
    print(1, "时间窗口", ledger.clock(ledger.minute("10:00") + 15))
    assert ledger.minute("10:05") < ledger.minute("10:15")


def stages(db, stop):
    decision()
    if stop < 2:
        return
    ledger.seed(db)
    print(2, "10:20 对账", [(r["order_id"], r["status"]) for r in ledger.batch(db, "10:20")])
    if stop < 3:
        return
    hits = rules.search("R02 没到账", db=db)
    assert hits[0]["id"] == "R02-v1"
    print(3, "可见规则", hits[0]["id"], hits[0]["text"])
    if stop < 4:
        return
    result = agent.investigate(db, "REC-017", mode="workflow", fault="invalid")
    assert result["model"] == "fallback" and result["evidence"] == ["TX-10086"]
    print(4, "拦截错误证据", result["summary"])
    if stop < 5:
        return
    issue = agent.investigate(db, "REC-018")
    assert issue["state"] == "WAITING_REVIEW"
    print(5, "检查点恢复", agent.resume(db, issue["task_id"], "待补充证据")["state"])
    if stop < 6:
        return
    with TestClient(create_app(db)) as client:
        assert client.get("/").status_code == 200
        print(6, "单机接口", client.get("/api/health").json())
    if stop < 7:
        return
    for group in evaluate.run("smoke"):
        print(7, group["mode"], group["passed"], "/", group["total"])
        assert group["passed"] == group["total"]
    if stop < 8:
        return
    with TestClient(create_app(db)) as client:
        report = client.get("/api/tasks/" + issue["task_id"] + "/export").json()
        print(8, "交付核验", report["order"], report["state"], report["note"])
        assert report["facts"]["diff_cents"] == 1000 and report["state"] == "REVIEWED"


if __name__ == "__main__":
    with TemporaryDirectory() as workspace:
        stages(Path(workspace) / "lab.sqlite3", STOP_AFTER)
