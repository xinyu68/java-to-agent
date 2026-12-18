def policy(facts):
    if "payment" not in facts:
        return "payment"
    if facts["payment"] == "paid" and "delivery" not in facts:
        return "delivery"
    return "finish"


facts = {}
tools = {"payment": "paid", "delivery": "timeout"}
for step in range(1, 4):
    action = policy(facts)
    if action == "finish":
        print(step, action, "仅汇总已知证据", facts)
        break
    facts[action] = tools[action]
    print(step, action, facts[action])
else:
    print("达到步数上限")
