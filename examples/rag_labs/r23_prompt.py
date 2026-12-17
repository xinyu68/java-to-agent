import json


def prepare(question, sources):
    if not sources:
        return "当前没有可用材料"
    return json.dumps({"question": question, "evidence": sources}, ensure_ascii=False)


q = "能寄去国外吗？"
print(prepare(q, []))
print(prepare(q, {"A8": "请提交发票抬头和税号。"}))
