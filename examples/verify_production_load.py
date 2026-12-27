"""受理与完成分开查账。十次真实应用请求，固定课堂故障，不测机器的极限吞吐。"""
import asyncio
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from fakeredis import FakeRedis
from fastapi.testclient import TestClient

from production.api import create_app
from production.gateway import Limited
from production.jobs import Store
from production.worker import tick


# region count
def verify(store):
    def fail(_):
        raise Limited("课堂额度耗尽")

    with TestClient(create_app(store)) as api, FakeRedis(decode_responses=True) as cache:
        paths = []
        for i in range(10):
            reply = api.post("/tasks", headers={"Idempotency-Key": f"load-{i}"},
                             json={"orders": ["D20"], "minute": 20})
            assert reply.status_code == 202
            paths.append("/tasks/" + reply.json()["task_id"])
        assert len(set(paths)) == 10
        api.post(paths[0] + "/cancel").raise_for_status()
        for i in range(7):
            asyncio.run(tick(store, cache, after_save=fail if i == 6 else None))
        counts = Counter(api.get(path).raise_for_status().json()["status"] for path in paths)
        terminal = sum(counts[s] for s in ("SUCCEEDED", "FAILED", "CANCELLED"))
        open_jobs = sum(counts[s] for s in ("QUEUED", "RUNNING", "WAITING_APPROVAL"))
        assert terminal + open_jobs == len(paths)
        print("受理", len(paths), "终态", terminal, "未完成", open_jobs)
        print("成功", counts["SUCCEEDED"], "失败", counts["FAILED"],
              "取消", counts["CANCELLED"], "排队", counts["QUEUED"])
        return counts
# endregion count


if __name__ == "__main__":
    with TemporaryDirectory() as root:
        store = Store("sqlite:///" + (Path(root) / "queue.db").as_posix())
        try:
            store.setup()
            verify(store)
        finally:
            store.engine.dispose()
