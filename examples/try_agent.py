"""默认离线。仅对合成订单做一次真实的选工具实验，无写入权限。"""
import os
from tempfile import TemporaryDirectory

from langgraph.checkpoint.memory import InMemorySaver

from agent.flow import build, config, initial


def selector(client, model):
    def choose(allowed, facts):
        if len(allowed) == 1:
            return allowed[0]
        reply = client.responses.create(
            model=model,
            instructions="只选择下一项只读查询，核实这笔普通订单的扣款和到账情况。",
            input=f"课堂订单 A17，已核实 {facts}",
            tools=[{"type": "function", "name": name, "description": desc,
                    "parameters": {"type": "object", "properties": {},
                                   "additionalProperties": False, "required": []},
                    "strict": True}
                   for name, desc in [("query_payment", "查询扣款"), ("query_delivery", "查询发放")]
                   if name in allowed],
            parallel_tool_calls=False, tool_choice="required", store=False,
        )
        calls = [item for item in reply.output if item.type == "function_call"]
        return calls[0].name if len(calls) == 1 else "stop"

    return choose


def run(choose=None):
    with TemporaryDirectory() as folder:
        graph = build(InMemorySaver(), folder + "/tickets.db", choose)
        state = graph.invoke(initial("demo", "alice", "A17", 5), config("demo"))
        print([e["name"] for e in state["events"] if e["kind"] == "tool"])
        print(state["status"], state["facts"].get("search_rules", {}).get("id"))
        return state


if __name__ == "__main__":
    if os.getenv("TUTORIAL_LIVE") == "1":
        from openai import OpenAI

        print("在线选择，可能产生费用")
        run(selector(OpenAI(timeout=15, max_retries=0), os.environ["OPENAI_MODEL"]))
    else:
        print("离线策略")
        run()
