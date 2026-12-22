# region prepare
import json


def prepare(question, sources):
    if not sources:
        return "当前没有可用材料"
    return json.dumps({"question": question, "evidence": sources}, ensure_ascii=False)


if __name__ == "__main__":
    q = "能寄去国外吗？"
    print(prepare(q, []))
    print(prepare(q, {"A8": "请提交发票抬头和税号。"}))
# endregion prepare


# region mail
def answer_mail(sources, generate):
    answers = {}
    for kind in ("纸质", "电子"):
        rule = f"{kind}发票仅限境内邮寄。"
        matches = {k: v for k, v in sources.items() if v == rule}
        if not matches:
            answers[kind] = "资料不足"
            continue
        key, quote = generate(prepare(f"{kind}发票能寄去国外吗？", matches))
        if key not in matches or quote != matches[key]:
            raise ValueError("证据不符")
        answers[kind] = f"{quote} [{key}]"
    return answers
# endregion mail
