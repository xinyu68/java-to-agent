"""同一篇文档、同一问题。记录 SDK 请求、实际读取和网页端收到的事件。"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx2
from fastapi.testclient import TestClient

from labs.l15_reader import frames
from qa import service
from qa.offline import offline_client, simulate


def replay():
    rows = []
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        reply = simulate(request)
        if case == "拒答" and not body.get("stream"):
            data = reply.json()
            data["output"].append({
                "type": "message", "id": "msg_deny", "role": "assistant",
                "status": "completed", "content": [{"type": "refusal", "refusal": "拒绝"}],
            })
            return httpx2.Response(200, json=data)
        if case == "中断" and body.get("stream"):
            first = reply.content.split(b"\n\n", 1)[0] + b"\n\n"
            return httpx2.Response(200, content=first, headers={"content-type": "text/event-stream"})
        return reply

    with TemporaryDirectory() as folder:
        app = service.build(Path(folder) / "paths.db", lambda: offline_client(respond))
        with TestClient(app, headers={"Authorization": "Bearer demo-a"}) as client:
            doc = {"title": "接口规范", "body": "接口查询支持分页。"}
            doc_id = client.post("/documents", json=doc).json()["id"]
            question = {"doc_id": doc_id, "question": "查询支持分页吗？"}
            for case in ("完成", "拒答", "中断"):
                requests.clear()
                with patch.object(service, "read_body", wraps=service.read_body) as read:
                    result = client.post("/ask/stream", json=question)
                result.raise_for_status()
                events = [(kind, data) for _, kind, data in frames(enumerate(result.iter_lines()))]
                rows.append({"case": case, "reads": read.call_count, "requests": requests.copy(),
                             "events": events})
    return rows


if __name__ == "__main__":
    for row in replay():
        names = [kind for kind, _ in row["events"]]
        print(row["case"], len(row["requests"]), row["reads"], " → ".join(names))
