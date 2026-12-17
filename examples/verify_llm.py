"""在临时库重放同一问题，不访问公网，不读写个人学习数据。"""
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from qa.service import build

with TemporaryDirectory() as folder, TestClient(build(Path(folder) / "demo.db")) as client:
    client.headers.update({"Authorization": "Bearer demo-a"})
    doc = {"title": "接口规范", "body": "接口查询支持分页。"}
    doc_id = client.post("/documents", json=doc).json()["id"]
    q = {"doc_id": doc_id, "question": "查询支持分页吗？"}
    reply = client.post("/ask", json=q).json()
    print("离线", reply["answer"], reply["tokens"])
    stream = client.post("/ask/stream", json=q)
    print([s for s in stream.text.splitlines() if s.startswith("event:")])
    follow = {"doc_id": doc_id, "previous": [q["question"]], "question": "再确认一下？"}
    print("追问", client.post("/ask", json=follow).json()["answer"])
    bob = {"Authorization": "Bearer demo-b"}
    print("换人", client.post("/ask", json=q, headers=bob).status_code)
