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
            for order, minute, expected in [("A17", 5, "wait"), ("T30", 20, "unknown"),
                                            ("X60", 25, "payment_unknown"), ("A17", 20, "review")]:
                response = client.post(url, json={"order": order, "minute": minute})
                assert response.status_code == 201
                task = response.json()
                assert task["status"] == expected
                if order in ("T30", "X60"):
                    assert "search_rules" not in task["evidence"]
                    reply = client.post(url + "/" + task["id"] + "/resume", json={"decision": "approve"})
                    assert reply.status_code == 409
                print(order, minute, task["status"], task["answer"])
            item = url + "/" + task["id"]
            assert task["status"] == "review"

        with TestClient(make_app(path)) as client:
            assert client.get(item).json()["status"] == "review"
            assert client.get(item, headers={"X-Demo-Key": "demo-b"}).status_code == 404
            for expected_code in (200, 409):
                reply = client.post(item + "/resume", json={"decision": "approve"})
                assert reply.status_code == expected_code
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
