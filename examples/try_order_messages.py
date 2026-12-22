"""真实 SDK、合成 HTTP。比较带历史回填和每次独立选路，不访问模型服务。"""
import json

import httpx2
from openai import OpenAI

from agent.selection import select_read
from agent_labs.a05_loop import accept, observe
from agent_native import investigate, model_policy
from qa.offline import envelope


def client_for(handler):
    return OpenAI(api_key="offline", base_url="https://demo.invalid/v1", max_retries=0,
                  http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))


def action(name, key, arguments="{}"):
    return {"type": "function_call", "id": "fc_" + key, "call_id": key, "name": name,
            "status": "completed", "arguments": arguments}


# region history
def with_history(client, order="T30"):
    items = [{"role": "user", "content": f"{order} 到账了吗"}]
    tools = [{"type": "function", "name": name, "strict": True,
              "parameters": {"type": "object", "properties": {},
                             "additionalProperties": False, "required": []}}
             for name in ("payment", "delivery")]
    used = set()
    for _ in range(4):
        response = client.responses.create(model="demo", input=items, tools=tools,
                                           parallel_tool_calls=False, store=False)
        if response.status != "completed":
            return "未完成"
        if any(p.type == "refusal" for x in response.output if x.type == "message"
               for p in x.content):
            return "拒绝"
        if any(x.type not in {"message", "function_call", "reasoning"} for x in response.output):
            return "不支持的输出"
        calls = [x for x in response.output if x.type == "function_call"]
        if not calls:
            return response.output_text.strip() or "缺少回答"
        name = select_read(response, ("payment", "delivery"))
        key = calls[0].call_id
        if name == "stop" or not isinstance(key, str) or not key.strip() or key in used:
            return "拒绝执行"
        used.add(key)
        call = {"tool": name, "call_id": key}
        reply = observe(order, call)
        accept(call, reply)
        items.extend(x.model_dump(exclude_none=True) for x in response.output)
        items.append({"type": "function_call_output", "call_id": key, "output": reply["content"]})
    return "达到上限"
# endregion history


# region replay
def replay_history():
    sizes = []

    def reply(request):
        items = json.loads(request.content)["input"]
        sizes.append(len(items))
        if len(items) == 1:
            out = action("payment", "c1")
        else:
            call, result = items[-2:]
            assert result["type"] == "function_call_output"
            assert call["call_id"] == result["call_id"]
            if result["call_id"] == "c1" and result["output"] == "paid":
                out = action("delivery", "c2")
            else:
                assert result["call_id"] == "c2" and result["output"] == "timeout"
                out = {"type": "message", "role": "assistant", "status": "completed", "id": "m1",
                       "content": [{"type": "output_text", "text": "状态未知", "annotations": []}]}
        return httpx2.Response(200, json=envelope([out], (45, 6)))

    with client_for(reply) as client:
        return with_history(client), sizes
# endregion replay


# region separate
def replay_selection(extra=False):
    rounds = []

    def reply(request):
        body = json.loads(request.content)
        offered = [t["name"] for t in body["tools"]]
        evidence = json.loads(body["input"])["evidence"]
        rounds.append((offered, list(evidence)))
        args = '{"owner":"alice"}' if extra and len(rounds) == 2 else "{}"
        call = action(offered[0], f"c{len(rounds)}", args)
        return httpx2.Response(200, json=envelope([call], (50, 8)))

    with client_for(reply) as client:
        status, facts = investigate(model_policy(client, "demo"))
        return status, facts, rounds
# endregion separate


if __name__ == "__main__":
    print(*replay_history())
    for extra in (False, True):
        status, facts, rounds = replay_selection(extra)
        for offered, seen in rounds:
            print(offered, "已知", seen)
        print(status, facts.get("search_rules", {}).get("id"), list(facts))
