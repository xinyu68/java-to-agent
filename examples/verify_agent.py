"""右键运行。不占端口。第二次创建应用时只复用磁盘数据库。"""
from pathlib import Path
from sqlite3 import connect
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from agent.api import make_app


def verify():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "case.db"
        url = "/agent/tasks"
        with TestClient(make_app(path)) as client:
            for order, minute in [("A17", 5), ("T30", 20), ("A17", 20)]:
                response = client.post(url, json={"order": order, "minute": minute})
                assert response.status_code == 201
                task = response.json()
                print(order, minute, task["status"], task["answer"])
            item = url + "/" + task["id"]
            assert task["status"] == "review"

        with TestClient(make_app(path)) as client:
            assert client.get(item).json()["status"] == "review"
            assert client.get(item, headers={"X-Demo-Key": "demo-b"}).status_code == 404
            for _ in range(2):
                reply = client.post(item + "/resume", json={"decision": "approve"})
                print(reply.status_code, reply.json().get("status", "conflict"))
            assert client.get(item).json()["status"] == "ticketed"
            assert reply.status_code == 409
            assert "event: ticket" in client.get(item + "/events").text

        db = connect(path)
        count = db.execute("SELECT count(*) FROM tickets").fetchone()[0]
        db.close()
        print("工单数", count)
        assert count == 1


if __name__ == "__main__":
    verify()
