"""只处理本篇无参数、单次、只读的 Responses 工具选择。"""
import json


def select_read(response, allowed):
    if response.status != "completed":
        return "stop"
    calls = []
    for item in response.output:
        if item.type == "message" and any(p.type == "refusal" for p in item.content):
            return "stop"
        if item.type == "function_call":
            calls.append(item)
    if len(calls) != 1 or calls[0].name not in allowed:
        return "stop"
    call = calls[0]
    if getattr(call, "status", None) not in (None, "completed"):
        return "stop"
    if not isinstance(call.arguments, str):
        return "stop"
    try:
        args = json.loads(call.arguments)
    except json.JSONDecodeError:
        return "stop"
    return call.name if args == {} else "stop"
