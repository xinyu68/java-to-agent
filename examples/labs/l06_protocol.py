def classify(response):
    if response["status"] != "completed":
        return "未完成"
    items = response["output"]
    parts = [p for x in items if x["type"] == "message" for p in x["content"]]
    if any(p["type"] == "refusal" for p in parts):
        return "拒答"
    if any(x["type"] == "function_call" for x in items):
        return "等待工具"
    text = "".join(p["text"] for p in parts if p["type"] == "output_text")
    return text.strip() or "缺少文本"


call = {"type": "function_call", "name": "read_document"}
msg = {"type": "message", "content": [{"type": "output_text", "text": "支持分页"}]}
for items in [[call], [{"type": "reasoning"}, msg], []]:
    print(classify({"status": "completed", "output": items}))
print(classify({"status": "incomplete", "output": [msg]}))
