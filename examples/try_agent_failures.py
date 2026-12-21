"""真实 OpenAI SDK 解析合成响应。内存传输不会访问外部服务。"""
import json

import httpx2
from openai import OpenAI

from qa.offline import envelope
from try_agent import selector


# region response
def response(case):
    call = {"type": "function_call", "id": "fc_demo", "call_id": "c1", "status": "completed",
            "name": "query_payment", "arguments": "{}"}
    if case == "extra":
        call["arguments"] = '{"owner":"alice"}'
    if case == "wrong":
        call["name"] = "create_ticket"
    if case == "broken":
        call["arguments"] = "{"
    packet = envelope([call], (50, 8))
    if case == "partial":
        packet.update(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
    return httpx2.Response(200, json=packet)
# endregion response


def select(case):
    def reply(request):
        names = [t["name"] for t in json.loads(request.content)["tools"]]
        assert names == ["query_payment", "query_delivery"]
        return response(case)

    with OpenAI(api_key="offline", base_url="https://demo.invalid/v1", max_retries=0,
                http_client=httpx2.Client(transport=httpx2.MockTransport(reply))) as sdk:
        return selector(sdk, "demo")(["query_payment", "query_delivery"], {"query_order": "普通"})


if __name__ == "__main__":
    for case in ("ok", "partial", "broken", "extra", "wrong"):
        print(case, select(case))
