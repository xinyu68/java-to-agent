import httpx
import httpx2
from openai import OpenAI

url = "https://demo.invalid/v1"
payload = {"model": "demo", "input": "接口支持分页吗？", "store": False}
reply = {
    "id": "resp_1", "object": "response", "status": "completed",
    "model": "demo", "created_at": 1,
    "output": [{"type": "message", "role": "assistant", "id": "msg_1",
                "status": "completed", "content": [
                    {"type": "output_text", "text": "支持。", "annotations": []}
                ]}],
}


def respond(request):
    print(request.method, request.url.path)
    return httpx.Response(200, json=reply)


with httpx.Client(transport=httpx.MockTransport(respond)) as http:
    r = http.post(url + "/responses", json=payload,
                  headers={"Authorization": "Bearer offline"})
    r.raise_for_status()
    print(r.json()["output"][0]["content"][0]["text"])

mock = httpx2.MockTransport(lambda req: httpx2.Response(200, json=reply))
with OpenAI(api_key="offline", base_url=url,
            http_client=httpx2.Client(transport=mock)) as client:
    result = client.responses.create(**payload)
    print(result.status, result.output_text)
