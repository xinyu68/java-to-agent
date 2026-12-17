"""本地替身只演示协议。用真实 SDK 读取合成的 HTTP 和 SSE，绝不联网。"""
import json

import httpx2
from openai import AsyncOpenAI


def envelope(output, counts):
    incoming, outgoing = counts
    return {
        "id": "resp_demo", "object": "response", "status": "completed",
        "model": "demo", "created_at": 1, "output": output,
        "usage": {"input_tokens": incoming, "output_tokens": outgoing,
                  "total_tokens": incoming + outgoing,
                  "input_tokens_details": {"cached_tokens": 0},
                  "output_tokens_details": {"reasoning_tokens": 0}},
    }


def event(kind, seq, **fields):
    obj = {"type": "response." + kind, "sequence_number": seq, **fields}
    return "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"


def simulate(request):
    payload = json.loads(request.content)
    items = payload["input"]
    user = json.loads(items[0]["content"])
    if not payload.get("stream"):
        call = {"type": "function_call", "name": "read_document",
                "arguments": json.dumps({"doc_id": user["doc_id"]}),
                "call_id": "call_demo", "id": "fc_demo", "status": "completed"}
        return httpx2.Response(200, json=envelope([call], (80, 10)))

    assert items[-1]["call_id"] == items[-2]["call_id"]
    body = json.loads(items[-1]["output"])["body"]
    topic = " ".join([*user["previous"], user["question"]])
    # 固定教学题。没有接入任何推理模型。
    if "分页" in topic and "接口查询支持分页。" in body.splitlines():
        parts = ["接口查询", "支持分页。"]
    else:
        parts = ["资料", "不足。"]
    message = {"id": "msg_demo", "role": "assistant", "type": "message",
               "status": "completed", "content": [
                   {"type": "output_text", "text": "".join(parts), "annotations": []}
               ]}
    stream = "".join(event("output_text.delta", i, delta=text, item_id="msg_demo",
                           output_index=0, content_index=0, logprobs=[])
                     for i, text in enumerate(parts))
    stream += event("completed", len(parts), response=envelope([message], (120, 8)))
    return httpx2.Response(200, headers={"Content-Type": "text/event-stream"},
                           content=stream.encode())


def offline_client(handler=simulate):
    transport = httpx2.MockTransport(handler)
    return AsyncOpenAI(
        api_key="offline", base_url="https://demo.invalid/v1",
        http_client=httpx2.AsyncClient(transport=transport), max_retries=0,
    )
