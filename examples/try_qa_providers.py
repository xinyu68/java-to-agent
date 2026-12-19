"""三种协议在同一个只读问题上的两轮回放。所有模型出站请求固定走内存。"""
import json

import httpx

from model_lab.providers import URLS, headers, parse, payload
from model_lab.replay import packet

QUESTION = "查文档 7，原样引用是否支持分页的句子。"
DOCUMENTS = {("alice", 7): "接口查询支持分页。", ("bob", 8): "只允许下载。"}


# region next
def followup(api, original, first, call_id, body):
    data = {k: v for k, v in original.items() if k != "tools"}
    output = json.dumps({"body": body}, ensure_ascii=False)
    if api == "responses":
        result = {"type": "function_call_output", "call_id": call_id, "output": output}
        data["input"] = [*original["input"], *first["output"], result]
    elif api == "chat":
        action = first["choices"][0]["message"]
        assistant = {"role": "assistant", "tool_calls": action["tool_calls"]}
        result = {"role": "tool", "tool_call_id": call_id, "content": output}
        data["messages"] = [*original["messages"], assistant, result]
    else:
        assistant = {"role": "assistant", "content": first["content"]}
        block = {"type": "tool_result", "tool_use_id": call_id, "content": output}
        result = {"role": "user", "content": [block]}
        data["messages"] = [*original["messages"], assistant, result]
    return data
# endregion next


def replay(request):
    api = next(a for a in URLS if URLS[a] == str(request.url))
    data = json.loads(request.content)
    if "tools" in data:
        return httpx.Response(200, json=packet(api, "tool"))
    result = packet(api, "text")
    if api == "responses":
        item = data["input"][-1]
        assert item["call_id"] == data["input"][-2]["call_id"]
        result["output"][-1]["content"][0]["text"] = json.loads(item["output"])["body"]
    elif api == "chat":
        item = data["messages"][-1]
        assert item["tool_call_id"] == data["messages"][-2]["tool_calls"][0]["id"]
        result["choices"][0]["message"]["content"] = json.loads(item["content"])["body"]
    else:
        item = data["messages"][-1]["content"][0]
        assert item["tool_use_id"] == data["messages"][-2]["content"][0]["id"]
        result["content"][0]["text"] = json.loads(item["content"])["body"]
    return httpx.Response(200, json=result)


# region qa
def run(api, owner):
    def post(data):
        response = client.post(URLS[api], headers=headers(api, "offline"), json=data)
        response.raise_for_status()
        return response.json()

    with httpx.Client(transport=httpx.MockTransport(replay), trust_env=False) as client:
        original = payload(api, "demo", QUESTION)
        first = post(original)
        call = parse(api, first, expected_id=7)
        if call.state != "tool":
            raise ValueError("缺少读取请求")
        body = DOCUMENTS.get((owner, call.doc_id))
        if body is None:
            return "不可见"
        answer = parse(api, post(followup(api, original, first, call.call_id, body)))
        if answer.state != "text" or answer.text != body:
            raise ValueError("缺少逐字证据")
        return answer.text
# endregion qa


if __name__ == "__main__":
    for protocol in URLS:
        print(protocol, run(protocol, "alice"), run(protocol, "bob"))
