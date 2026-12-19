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

if response["id"] != request["id"]:
    raise ValueError("响应编号不匹配")
print(request["method"], request["params"]["name"], response["id"])
print(response["result"]["structuredContent"])
