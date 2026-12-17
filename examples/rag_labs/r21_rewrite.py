def variants(question):
    result = [question]
    if "退的钱" in question and "不想退" not in question:
        result.append(question.replace("退的钱", "退款"))
    return list(dict.fromkeys(result))


text = "退款审核通过后三个工作日内原路退回。"
for q in variants("R04 退的钱什么时候回来？"):
    print(q, "退款" in q and "退款" in text)
