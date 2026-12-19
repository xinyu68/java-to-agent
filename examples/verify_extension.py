"""一键验收。每次使用独立数据库，不需要先运行 main_extension.py。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from extension.service import create_app


def headers(api: TestClient, account: str, scope: str = ""):
    result = api.post(
        "/token",
        auth=(account, "demo-only"),
        data={"grant_type": "client_credentials", "scope": scope},
    )
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def verify(target: Path | str, redis_url: str | None = None):
    with TestClient(create_app(target, redis_url)) as api:
        writer = headers(api, "blue-editor")
        reader = headers(api, "blue-reader")
        other = headers(api, "green-reader")
        path = "/documents"
        bad = api.post(path, headers=writer, json={"titles": ["A", "A"]})
        created = api.post(path, headers=writer, json={"titles": ["A", "B"]})
        assert (bad.status_code, created.status_code) == (409, 201)
        print("冲突与重试", bad.status_code, created.status_code)
        url = f"{path}/{created.json()['ids'][0]}"
        for expected in ("miss", "hit"):
            response = api.get(url, headers=reader)
            assert response.status_code == 200 and response.headers["X-Lab-Cache"] == expected
            assert response.json()["title"] == "A"
            print("同租户读取", response.status_code, expected)
        statuses = [
            api.get(url).status_code,
            api.post(path, headers=reader, json={"titles": ["C"]}).status_code,
            api.get(url, headers=other).status_code,
        ]
        print("未认证、只读写入、跨租户读取", *statuses)
        assert statuses == [401, 403, 404]


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(directory) / "demo.db")
