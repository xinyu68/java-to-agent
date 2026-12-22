# region basic
import json

from pydantic import BaseModel, ConfigDict, ValidationError

call = {
    "id": "fc_42", "type": "function_call", "call_id": "call_7",
    "name": "read_document", "arguments": '{"doc_id":7}',
}
print(type(call["arguments"]).__name__)
args = json.loads(call["arguments"])
print(call["name"], args["doc_id"])
print("回填使用", call["call_id"])
# endregion basic


# region strict
class ReadArgs(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    doc_id: int


def execute(request, expected, read):
    if request["type"] != "function_call" or request["name"] != "read_document":
        raise ValueError("未知工具")
    cid = request["call_id"]
    if not isinstance(cid, str) or not cid.strip():
        raise ValueError("缺少调用编号")
    parsed = ReadArgs.model_validate_json(request["arguments"])
    if parsed.doc_id != expected:
        raise ValueError("超出用户选择")
    return cid, read(parsed.doc_id)


reads = []
for raw in ['{"doc_id":"7"}', '{"doc_id":true}', '{"doc_id":7,"owner":"alice"}', '{"doc_id":7}']:
    try:
        cid, _ = execute({**call, "arguments": raw}, 7, reads.append)
        print(cid, reads)
    except ValidationError as exc:
        print(exc.errors()[0]["type"], reads)
# endregion strict
