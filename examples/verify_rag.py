from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from rag.service import build


def demo(models=None, generator=None):
    with TemporaryDirectory() as tmp:
        app = build(Path(tmp) / "rag.db", models, generator)
        with TestClient(app, headers={"Authorization": "Bearer demo-a"}) as client:
            for title, body in [("接口规范", "接口查询支持分页。每页最多 50 条。"),
                                ("导出规范", "支持 CSV 文件。")]:
                doc = client.post("/documents", json={"title": title, "body": body}).json()
                client.post(f"/documents/{doc['id']}/index", json={}).raise_for_status()
            q = {"question": "查询支持分页吗？"}
            response = client.post("/rag/ask", json=q)
            response.raise_for_status()
            print(response.json()["answer"])
            if not generator:
                text = client.post("/rag/stream", json=q).text
                print([s[7:] for s in text.splitlines() if s.startswith("event: ")])
                bob = client.post("/rag/ask", json=q, headers={"Authorization": "Bearer demo-b"})
                print("Bob", bob.json()["answer"])
                print(client.post("/evaluation/run").json())


if __name__ == "__main__":
    demo()
