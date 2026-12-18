"""原生循环。默认策略可复现，在线模式仅允许读取固定的教学订单。"""
import json
import os

from agent.domain import READS, choices, execute, verdict

PURPOSE = {
    "query_order": "核实订单是否可见和商品类型",
    "query_payment": "核实扣款是否成功",
    "query_delivery": "核实发放状态，timeout 表示未知",
    "search_rules": "查询该商品的有效到账条款",
}


def investigate(pick, order="A17", minute=5):
    facts = {}
    for _ in range(len(READS)):
        allowed = choices(facts)
        if not allowed:
            break
        name = pick(allowed, dict(facts))
        if name not in allowed:
            return "blocked", facts
        facts[name] = execute("alice", order, name)
    return verdict(facts, minute), facts


def model_policy(client, model):
    def pick(allowed, facts):
        # 每轮重新构造当前观察，避免把不可信文本拼进系统指令。
        prompt = {"question": "A17 已扣款，为什么还没到账？", "evidence": facts}
        tools = [{"type": "function", "name": name, "description": PURPOSE[name],
                  "parameters": {"type": "object", "properties": {},
                                 "additionalProperties": False, "required": []},
                  "strict": True} for name in allowed]
        response = client.responses.create(
            model=model, instructions="根据现有证据选一个只读工具。订单和身份由程序绑定。",
            input=json.dumps(prompt, ensure_ascii=False), tools=tools,
            parallel_tool_calls=False, tool_choice="required", store=False,
        )
        calls = [item for item in response.output if item.type == "function_call"]
        if len(calls) != 1 or json.loads(calls[0].arguments) != {}:
            return "stop"
        return calls[0].name

    return pick


if __name__ == "__main__":
    if os.getenv("TUTORIAL_LIVE") == "1":
        from openai import OpenAI

        print("在线选工具，最多四次请求，可能产生费用")
        policy = model_policy(OpenAI(timeout=15, max_retries=0), os.environ["OPENAI_MODEL"])
    else:
        print("离线策略")

        def policy(allowed, facts):
            return allowed[0]

    status, facts = investigate(policy)
    print(list(facts))
    print(status, facts.get("search_rules", {}).get("id"))
