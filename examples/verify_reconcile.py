"""右键运行。临时工作区与工作台隔离，不会触发真实模型调用。"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from reconcile import agent, evaluate, ledger, mcp_tools


def verify():
    with TemporaryDirectory() as temp:
        db = Path(temp) / "demo.sqlite3"
        ledger.seed(db)
        for at in ("10:05", "10:12"):
            task = agent.investigate(db, "REC-017", at)
            print(at, task["status"], task["summary"])
        issue = agent.investigate(db, "REC-017", fault="timeout")
        assert issue["state"] == "WAITING_REVIEW"
        for _ in range(2):
            reviewed = agent.resume(db, issue["task_id"], "记录超时，等待下游确认")
            assert reviewed["state"] == "REVIEWED"
        assert len(agent.tasks(db)) == 3
        print("超时复核与重复恢复通过")
        print("MCP", asyncio.run(mcp_tools.probe(db)))
    evaluate.retrieval()
    for group in evaluate.run("dev"):
        print(group["mode"], group["passed"], "/", group["total"], group["median_ms"], "ms")
        assert group["passed"] == group["total"], [x for x in group["cases"] if not x["ok"]]


if __name__ == "__main__":
    verify()
