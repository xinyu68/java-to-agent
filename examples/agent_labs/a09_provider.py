"""选修。需要 langchain-openai，离线拦截同步 Chat Completions 请求。"""
import json

import httpx2

if __package__:
    from .a09_verified import ask
else:
    from a09_verified import ask


def offline(order):
    from langchain_openai import ChatOpenAI

    requests = []

    def reply(request):
        assert request.url.path == "/v1/chat/completions"
        body = json.loads(request.content)
        messages = body["messages"]
        requests.append([m["role"] for m in messages])
        if len(requests) == 1:
            schema, = body["tools"]
            assert schema["function"]["name"] == "payment"
            assert not schema["function"]["parameters"].get("properties")
            fn = {"name": "payment", "arguments": "{}"}
            call = {"id": "p1", "type": "function", "function": fn}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
            reason = "tool_calls"
        else:
            assert len(requests) == 2
            tool = messages[-1]
            assert tool["role"] == "tool" and tool["tool_call_id"] == "p1"
            answer = "已扣款" if tool["content"] == "paid" else "状态未知"
            message = {"role": "assistant", "content": answer}
            reason = "stop"
        return httpx2.Response(200, json={
            "id": "chatcmpl-demo", "object": "chat.completion", "model": "demo", "created": 1,
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
        })

    with httpx2.Client(transport=httpx2.MockTransport(reply)) as client:
        model = ChatOpenAI(model="demo", api_key="offline", http_client=client,
                           base_url="https://demo.invalid/v1", max_retries=0,
                           use_responses_api=False, http_socket_options=())
        answer, _ = ask(model, order)
    return answer, requests


if __name__ == "__main__":
    for order in ("A17", "B01"):
        print(order, *offline(order))
