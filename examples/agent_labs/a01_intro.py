def next_action(observation):
    return {
        "paid": "查发放",
        "sent": "给出记录",
        "empty": "查规则",
        "timeout": "保留未知",
    }.get(observation, "请求补充信息")


for result in ("paid", "empty", "timeout"):
    print(result, "→", next_action(result))
