from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from agent.api import make_app

with TemporaryDirectory() as folder, TestClient(make_app(Path(folder) / "agent.db")) as c:
    url = "/agent/tasks"
    payload = {"order": "A17", "minute": 20}
    task = c.post(url, json=payload).json()["id"]
    other = {"X-Demo-Key": "demo-b"}
    for suffix in ("", "/trace", "/events"):
        print(c.get(f"{url}/{task}{suffix}", headers=other).status_code)
    print(c.post(url, json={**payload, "owner": "alice"}, headers=other).status_code)
    print(c.post(url, json=payload, headers=other).json()["status"])
