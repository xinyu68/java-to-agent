import json

# 一次离线演算。省去 HTTP 请求头和传输层，只保留 JSON-RPC 消息体。
request = {
    "jsonrpc": "2.0",
    "id": 7,
    "method": "tools/call",
    "params": {
        "_meta": {
            "io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientCapabilities": {},
            "io.modelcontextprotocol/clientInfo": {"name": "classroom", "version": "1.0.0"},
        },
        "name": "query_delivery",
        "arguments": {"order_id": "A17"},
    },
}
data = {"order_id": "A17", "status": "empty"}
response = {
    "jsonrpc": "2.0",
    "id": 7,
    "result": {
        "resultType": "complete",
        "content": [{"type": "text", "text": json.dumps(data)}],
        "structuredContent": data,
        "isError": False,
    },
}


def receive(pending, frame):
    if frame.get("jsonrpc") != "2.0":
        raise ValueError("版本不符")
    if "method" in frame:
        return "独立请求" if "id" in frame else "通知"
    key = frame.get("id")
    if type(key) not in (str, int) or key not in pending:
        raise ValueError("响应编号不匹配")
    order = pending.pop(key)
    if "error" in frame:
        return "协议错误"
    result = frame.get("result")
    if not isinstance(result, dict):
        raise ValueError("缺少结果")
    if result.get("resultType") == "input_required":
        return "需要补充输入"
    if result.get("resultType") != "complete" or result.get("isError", False) is not False:
        return "停止"
    body = result.get("structuredContent")
    if not isinstance(body, dict) or body.get("order_id") != order:
        raise ValueError("回执与订单不符")
    if body.get("status") not in ("sent", "empty", "timeout"):
        raise ValueError("发放状态无效")
    return order, body["status"]


if __name__ == "__main__":
    print(receive({request["id"]: "A17"}, response))
    # 独立的另一组请求。补充输入及订阅相关字段按本例关注范围省略。
    waiting = {7: "A17", 8: "D20"}
    more = {"resultType": "input_required", "inputRequests": {}}
    notice = {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"}
    sent = {"order_id": "D20", "status": "sent"}
    done = {**response["result"], "content": [{"type": "text", "text": json.dumps(sent)}],
            "structuredContent": sent}
    for frame in ({"jsonrpc": "2.0", "id": 7, "result": more},
                  notice, {"jsonrpc": "2.0", "id": 8, "result": done}):
        print(receive(waiting, frame), "仍在等待", list(waiting))
