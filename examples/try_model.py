"""默认只演练。仅手动开启后，才向官方端点发送固定教学数据，可能计费。"""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from openai import AsyncOpenAI

from qa.service import build


def remote_client():
    return AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"],
                       base_url="https://api.openai.com/v1", max_retries=0)


def demo(folder, live):
    path = Path(folder) / "trial.db"
    if live:
        model = os.environ.get("OPENAI_MODEL", "").strip()
        if not model or not os.environ.get("OPENAI_API_KEY"):
            raise ValueError("请配置 OPENAI_MODEL 与 OPENAI_API_KEY")
        app = build(path, remote_client, timeout=60, model=model)
    else:
        app = build(path)
    with TestClient(app, headers={"Authorization": "Bearer demo-a"}) as client:
        doc = {"title": "接口规范", "body": "接口查询支持分页。"}
        doc_id = client.post("/documents", json=doc).json()["id"]
        result = client.post("/ask", json={"doc_id": doc_id, "question": "支持分页吗？"})
        print(result.status_code, result.json())


if __name__ == "__main__":
    enabled = os.getenv("TUTORIAL_LIVE") == "1"
    print("真实模型" if enabled else "离线模拟")
    with TemporaryDirectory() as directory:
        demo(directory, enabled)
