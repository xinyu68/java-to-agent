import json

call = {
    "id": "fc_42", "type": "function_call", "call_id": "call_7",
    "name": "read_document", "arguments": '{"doc_id":7}',
}
print(type(call["arguments"]).__name__)
args = json.loads(call["arguments"])
print(call["name"], args["doc_id"])
print("回填使用", call["call_id"])
