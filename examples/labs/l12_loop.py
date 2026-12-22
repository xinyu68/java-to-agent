import json

from pydantic import BaseModel, ConfigDict, Field


class Args(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    doc_id: int = Field(gt=0)


def lookup(owner, doc_id):
    data = {("alice", 7): "支持分页。", ("bob", 8): "内部草稿。"}
    return data.get((owner, doc_id))


def execute(call, owner, selected):
    if call["type"] != "function_call" or call["name"] != "read_document":
        raise ValueError("未知工具")
    if not isinstance(call["call_id"], str) or not call["call_id"].strip():
        raise ValueError("缺少关联编号")
    args = Args.model_validate_json(call["arguments"])
    if args.doc_id != selected:
        raise ValueError("超出本次范围")
    body = lookup(owner, args.doc_id)
    if body is None:
        raise LookupError("无可见文档")
    return {"type": "function_call_output", "call_id": call["call_id"],
            "output": json.dumps({"body": body}, ensure_ascii=False)}


items = [{"role": "user", "content": "读第 7 篇，支持分页吗？"}]
first = [{"type": "function_call", "name": "read_document",
          "call_id": "call_7", "arguments": '{"doc_id":7}'}]
items.extend(first)
items.append(execute(first[0], "alice", 7))
print(len(items), items[-1]["call_id"])
print(items[-1]["output"])
