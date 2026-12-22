import json

import httpx
import httpx2
from openai import OpenAI

url = "https://demo.invalid/v1"
reply = {
    "id": "resp_1", "object": "response", "status": "completed",
    "model": "demo", "created_at": 1,
    "output": [{"type": "message", "role": "assistant", "id": "msg_1",
                "status": "completed", "content": [
                    {"type": "output_text", "text": "支持。", "annotations": []}
                ]}],
}


def compare(question):
    payload = {"model": "demo", "input": question, "store": False}
    seen = []

    def record(request, response_type):
        body = json.loads(request.content)
        seen.append((request.method, request.url.path, body["input"]))
        return response_type(200, json=reply)

    http_mock = httpx.MockTransport(lambda r: record(r, httpx.Response))
    with httpx.Client(transport=http_mock) as http:
        r = http.post(url + "/responses", json=payload,
                      headers={"Authorization": "Bearer offline"})
        r.raise_for_status()
        first_text = r.json()["output"][0]["content"][0]["text"]

    sdk_mock = httpx2.MockTransport(lambda r: record(r, httpx2.Response))
    with OpenAI(api_key="offline", base_url=url,
                http_client=httpx2.Client(transport=sdk_mock), max_retries=0) as client:
        result = client.responses.create(**payload)
    return seen, first_text, result.output_text


if __name__ == "__main__":
    sent, manual, sdk = compare("接口支持分页吗？")
    for row in sent:
        print(*row)
    print(manual, sdk)
