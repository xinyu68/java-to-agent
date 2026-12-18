from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from agent.api import make_app

with TemporaryDirectory() as folder, TestClient(make_app(Path(folder) / "agent.db")) as c:
    url = "/agent/tasks"
    result = c.post(url, json={"order": "A17", "minute": 20})
    print(result.status_code, result.json()["status"])
    path = url + "/" + result.json()["id"]
    print(c.get(path).json()["evidence"]["search_rules"]["id"])
    print(c.post(path + "/cancel").json()["status"])
    print(c.post(path + "/resume", json={"decision": "approve"}).status_code)
