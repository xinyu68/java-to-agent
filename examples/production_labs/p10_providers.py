"""用两种虚构供应商格式演示 HTTP 适配。请求不会离开当前进程。"""
import json

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Answer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    text: str = Field(min_length=1)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


def ask(client, vendor, prompt):
    if vendor == "east":
        response = client.post("/east", json={"message": prompt})
    elif vendor == "west":
        response = client.post("/west", json={"parts": [prompt]})
    else:
        raise ValueError("未知供应商")
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict):
        raise ValueError("回包必须是对象")
    if vendor == "east":
        return Answer(text=body.get("reply"), input_tokens=body.get("in"),
                      output_tokens=body.get("out"))
    return Answer(text=body.get("content"), input_tokens=body.get("prompt_count"),
                  output_tokens=body.get("completion_count"))


def fixture(request):
    payload = json.loads(request.content)
    if request.url.path == "/east":
        assert "message" in payload
        return httpx.Response(200, json={"reply": "等待复核", "in": 80, "out": 6})
    assert "parts" in payload
    count = "6" if payload["parts"] == ["坏样本"] else 6
    return httpx.Response(200, json={"content": "等待复核", "prompt_count": 90,
                                   "completion_count": count})


if __name__ == "__main__":
    with httpx.Client(base_url="https://demo.invalid", transport=httpx.MockTransport(fixture)) as c:
        for name, question in [("east", "A17"), ("west", "A17"), ("west", "坏样本")]:
            try:
                result = ask(c, name, question)
                print(name, result.text, result.input_tokens, result.output_tokens)
            except ValidationError as exc:
                issue = exc.errors()[0]
                print(name, issue["loc"][0], issue["type"])
