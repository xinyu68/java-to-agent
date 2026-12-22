"""用同一文档和问题保留两条合成记录。默认只打印，在 PyCharm 可保存为 JSON。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx2
from fastapi.testclient import TestClient

from labs.l15_reader import frames
from qa.offline import offline_client, simulate
from qa.service import build


def replay():
    rows = []
    calls = []

    def capture(req):
        body = json.loads(req.content)
        reply = simulate(req)
        if not body.get("stream"):
            return reply
        calls.append(body["input"][-1]["call_id"])
        if cut:
            # 合成模型只给第一帧就关闭连接，应用应把缺少终态转换为 failed。
            first = reply.content.split(b"\n\n", 1)[0] + b"\n\n"
            return httpx2.Response(200, content=first,
                                   headers={"content-type": "text/event-stream"})
        return reply

    with TemporaryDirectory() as folder:
        app = build(Path(folder) / "trace.db", lambda: offline_client(capture))
        with TestClient(app, headers={"Authorization": "Bearer demo-a"}) as client:
            doc = {"title": "接口规范", "body": "接口查询支持分页。"}
            doc_id = client.post("/documents", json=doc).json()["id"]
            question = {"doc_id": doc_id, "question": "支持分页吗？"}
            for cut in (False, True):
                result = client.post("/ask/stream", json=question)
                result.raise_for_status()
                # TestClient 会缓冲响应，只取服务端报告的时间。
                events = list(frames((None, line) for line in result.iter_lines()))
                _, end, data = events[-1]
                rows.append({"case": "cut" if cut else "ok", "doc_id": doc_id,
                             "call_id": calls[-1], "events": [kind for _, kind, _ in events],
                             "end": end, **data})
    return rows


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, indent=2))
