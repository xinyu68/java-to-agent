"""固定一次工具调用，再流式接收答案。"""
from time import perf_counter

from .protocol import READ, RULE, feedback, select_call


async def answer(client, model, question, lookup):
    start = perf_counter()
    items = [{"role": "user", "content": question.model_dump_json()}]
    common = dict(model=model, instructions=RULE, store=False, tools=[READ],
                  max_output_tokens=1024)
    first = await client.responses.create(
        **common, input=items, include=["reasoning.encrypted_content"],
        tool_choice={"type": "function", "name": READ["name"]},
        parallel_tool_calls=False,
    )
    call = select_call(first, question.doc_id)
    body = await lookup(question.doc_id)
    if len(body) > 2000:
        raise ValueError("请先选取短文档")
    items.extend(first.output)
    items.append(feedback(call, body))
    stream = await client.responses.create(
        **common, input=items, tool_choice="none", stream=True,
    )
    parts = []
    first_ms = None
    async with stream:
        async for event in stream:
            if event.type == "response.output_text.delta" and event.delta:
                if first_ms is None:
                    first_ms = round((perf_counter() - start) * 1000)
                parts.append(event.delta)
                yield "chunk", {"text": event.delta}
            elif event.type == "response.completed":
                final = event.response
                refused = any(p.type == "refusal" for item in final.output
                              if item.type == "message" for p in item.content)
                if (refused or final.status != "completed" or not parts
                        or final.output_text != "".join(parts)):
                    raise ValueError("输出不完整")
                usages = [first.usage, final.usage]
                tokens = sum(u.total_tokens for u in usages) if all(usages) else None
                yield "done", {"doc_id": question.doc_id, "tokens": tokens,
                               "first_ms": first_ms,
                               "total_ms": round((perf_counter() - start) * 1000)}
                return
            elif event.type in {"response.failed", "response.incomplete", "error",
                                "response.refusal.delta"}:
                raise ValueError("没有可用的完整回答")
    raise ValueError("缺少完成事件")
