"""右键运行，在独立临时库中走完一轮接口调用。"""
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from shelf.app import create_app

with TemporaryDirectory() as tmp, TestClient(create_app(Path(tmp) / "demo.db")) as client:
    client.headers["Authorization"] = "Bearer demo-a"
    file = Path(__file__).resolve().parent / "basics" / "data" / "guide.md"
    raw = file.read_bytes()
    response = client.post("/documents/upload", files={"file": (file.name, raw)})
    assert response.status_code == 201
    item = response.json()
    print("上传", item)
    path = f"/documents/{item['id']}"
    matches = client.post("/documents/search", json={"query": "分页"}).json()
    assert matches == [{"id": item["id"], "title": "接口规范"}]
    print("检索", matches)
    download = client.get(path + "/download")
    assert download.status_code == 200
    assert download.text == raw.decode("utf-8-sig")
    denied = client.get(path, headers={"Authorization": "Bearer demo-b"})
    print("另一位读者", denied.status_code)
    assert denied.status_code == 404
    assert client.delete(path).status_code == 204
    deleted = client.get(path)
    print("删除后", deleted.status_code)
    assert deleted.status_code == 404
