"""只归一化本课用到的协议子集，不执行工具。"""
import json
import os
from dataclasses import dataclass

import httpx

from qa.protocol import READ, ReadArgs

URLS = {
    "responses": "https://api.openai.com/v1/responses",
    "chat": "https://api.openai.com/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
}


def credentials(api):
    vendor = "ANTHROPIC" if api == "anthropic" else "OPENAI"
    key = os.getenv(vendor + "_API_KEY", "").strip()
    model = os.getenv(vendor + "_MODEL", "").strip()
    if not key or not model:
        raise ValueError(f"需要 {vendor}_API_KEY 和 {vendor}_MODEL")
    return key, model


def headers(api, key):
    if api == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2026-10-21"}
    return {"Authorization": f"Bearer {key}"}


# region request
def payload(api, model, question):
    messages = [{"role": "user", "content": question}]
    if api == "responses":
        return dict(model=model, input=messages, tools=[READ],
                    max_output_tokens=1024, store=False)
    if api == "chat":
        function = {k: v for k, v in READ.items() if k != "type"}
        return dict(model=model, messages=messages, max_completion_tokens=1024,
                    tools=[{"type": "function", "function": function}], store=False)
    if api == "anthropic":
        tool = dict(name=READ["name"], description=READ["description"],
                    input_schema=READ["parameters"])
        return dict(model=model, messages=messages, tools=[tool], max_tokens=1024)
    raise ValueError("未知协议")
# endregion request


# region result
@dataclass(frozen=True)
class Result:
    state: str
    tokens: tuple[int, int] | None = None
    text: str = ""
    call_id: str = ""
    doc_id: int | None = None


def counts(api, body):
    usage = body.get("usage") or {}
    keys = ("prompt_tokens", "completion_tokens") if api == "chat" else (
        "input_tokens", "output_tokens"
    )
    a, b = (usage.get(key) for key in keys)
    if type(a) is int and type(b) is int and min(a, b) >= 0:
        return a, b
    return None
# endregion result


# region parse
def parse(api, body, expected_id=7):
    """一次请求只接受一个候选、至多一个工具。未完成或拒答时丢弃全部候选。"""
    usage = counts(api, body)
    calls = []
    if api == "responses":
        if body["status"] != "completed":
            return Result("incomplete", usage)
        items = body["output"]
        parts = [p for item in items if item["type"] == "message" for p in item["content"]]
        if any(p["type"] == "refusal" for p in parts):
            return Result("refusal", usage)
        if any(c.get("status") not in (None, "completed")
               for c in items if c["type"] == "function_call"):
            return Result("incomplete", usage)
        text = "".join(p["text"] for p in parts if p["type"] == "output_text")
        calls = [(c["call_id"], c["name"], c["arguments"])
                 for c in items if c["type"] == "function_call"]
    elif api == "chat":
        choice, = body["choices"]
        msg = choice["message"]
        if msg.get("refusal"):
            return Result("refusal", usage)
        text = msg.get("content") or ""
        calls = [(c["id"], c["function"]["name"], c["function"]["arguments"])
                 for c in msg.get("tool_calls") or []]
        if choice["finish_reason"] != ("tool_calls" if calls else "stop"):
            return Result("incomplete", usage)
    elif api == "anthropic":
        if body["stop_reason"] == "refusal":
            return Result("refusal", usage)
        parts = body["content"]
        text = "".join(p["text"] for p in parts if p["type"] == "text")
        calls = [(p["id"], p["name"], p["input"]) for p in parts if p["type"] == "tool_use"]
        if body["stop_reason"] != ("tool_use" if calls else "end_turn"):
            return Result("incomplete", usage)
    else:
        raise ValueError("未知协议")
    if calls:
        call_id, args = single_read(calls, api, expected_id)
        return Result("tool", usage, call_id=call_id, doc_id=args.doc_id)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("空文本")
    return Result("text", usage, text)
# endregion parse


# region read
def single_read(calls, api, expected_id):
    if len(calls) != 1:
        raise ValueError("本实验只允许一个工具请求")
    call_id, name, raw = calls[0]
    if not isinstance(call_id, str) or not call_id.strip() or name != READ["name"]:
        raise ValueError("工具或关联编号错误")
    args = (ReadArgs.model_validate(raw) if api == "anthropic"
            else ReadArgs.model_validate_json(raw))
    if args.doc_id != expected_id:
        raise ValueError("越过本次选择的文档范围")
    return call_id, args
# endregion read


# region probe
def text_probe(api, lines):
    """仅探测单行 data 的文字流，必须见到正常终态。生产端用 SDK 解码完整 SSE。"""
    chunks, stopped = [], False
    for line in lines:
        if not line.startswith("data:"):
            continue
        raw = line[5:].strip()
        if api == "chat" and raw == "[DONE]":
            break
        event = json.loads(raw)
        kind = event.get("type")
        if "error" in event:
            return Result("incomplete")
        if api == "responses":
            if kind == "response.completed":
                return parse(api, event["response"])
            if kind in ("response.failed", "response.incomplete", "error"):
                return Result("incomplete")
        elif api == "chat":
            if not event["choices"]:
                continue
            choice, = event["choices"]
            delta = choice["delta"]
            if delta.get("refusal") or delta.get("tool_calls"):
                return Result("incomplete")
            chunks.append(delta.get("content") or "")
            if choice["finish_reason"] is not None:
                stopped = choice["finish_reason"] == "stop"
        elif api == "anthropic":
            if kind == "content_block_delta" and event["delta"]["type"] == "text_delta":
                chunks.append(event["delta"]["text"])
            if kind == "message_delta":
                stopped = event["delta"].get("stop_reason") == "end_turn"
            if kind == "message_stop":
                break
    else:
        return Result("interrupted")
    if stopped and "".join(chunks).strip():
        return Result("text", text="".join(chunks))
    return Result("incomplete")
# endregion probe


def ask(client, api, key, model, question, *, stream=False):
    body = payload(api, model, question)
    if stream:
        body["stream"] = True
    with client.stream("POST", URLS[api], headers=headers(api, key), json=body) as response:
        response.raise_for_status()
        if stream:
            try:
                return text_probe(api, response.iter_lines())
            except (httpx.TransportError, json.JSONDecodeError):
                return Result("interrupted")
        response.read()
        return parse(api, response.json())
