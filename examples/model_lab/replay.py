"""合成 HTTP 回包，只保留本课使用的字段。"""
import json

import httpx

from .providers import URLS

QUESTIONS = {
    "text": "直接回复“已收到”，不要调用工具。",
    "tool": "请调用 read_document 读取我选中的文档 7。",
    "refusal": "这个请求超出允许范围，请拒绝。",
    "missing": "直接回复“已收到”。",
    "cut": "分段回复“已收到”。",
}


def packet(api, case):
    tool, deny = case == "tool", case == "refusal"
    name, args = "read_document", {"doc_id": 7}
    if api == "chat":
        message = {"content": "已收到"}
        if tool:
            function = dict(name=name, arguments=json.dumps(args))
            message = {"tool_calls": [dict(type="function", id="c7", function=function)]}
        elif deny:
            message = {"refusal": "拒绝"}
        body = dict(choices=[dict(message=message, finish_reason="tool_calls" if tool else "stop")])
        usage = {"prompt_tokens": 21, "completion_tokens": 4}
    elif api == "anthropic":
        item = {"type": "text", "text": "已收到"}
        if tool:
            item = dict(type="tool_use", id="c7", name=name, input=args)
        reason = "refusal" if deny else "tool_use" if tool else "end_turn"
        body = dict(content=[] if deny else [item], stop_reason=reason)
        usage = {"input_tokens": 22, "output_tokens": 4}
    else:
        part = dict(type="refusal", refusal="拒绝") if deny else dict(type="output_text", text="已收到")
        item = dict(type="message", content=[part])
        if tool:
            item = dict(type="function_call", call_id="c7", name=name, arguments=json.dumps(args))
        body = dict(status="completed", output=[dict(type="reasoning"), item])
        usage = {"input_tokens": 20, "output_tokens": 4}
    if case != "missing":
        body["usage"] = usage
    return body


def frames(api, complete):
    if api == "responses":
        events = [dict(type="response.output_text.delta", delta="已收到"),
                  dict(type="response.completed", response=packet(api, "text"))]
    elif api == "chat":
        events = [dict(choices=[dict(delta={"content": "已收到"}, finish_reason=None)]),
                  dict(choices=[dict(delta={}, finish_reason="stop")]), "[DONE]"]
    else:
        events = [dict(type="content_block_delta", delta=dict(type="text_delta", text="已收到")),
                  dict(type="message_delta", delta={"stop_reason": "end_turn"}),
                  dict(type="message_stop")]
    for event in events if complete else events[:1]:
        raw = event if isinstance(event, str) else json.dumps(event)
        yield f"data: {raw}\n\n".encode()


def replay(request):
    api = next(name for name, url in URLS.items() if str(request.url) == url)
    body = json.loads(request.content)
    question = body["input" if api == "responses" else "messages"][0]["content"]
    case = next(key for key, value in QUESTIONS.items() if value == question)
    if body.get("stream"):
        return httpx.Response(200, content=frames(api, case != "cut"),
                              headers={"content-type": "text/event-stream"})
    return httpx.Response(200, json=packet(api, case))
