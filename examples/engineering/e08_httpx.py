import json

import httpx
from pydantic import BaseModel, ValidationError


class SearchResponse(BaseModel):
    items: list[str]


def simulate(request: httpx.Request) -> httpx.Response:
    query = json.loads(request.content)["query"]
    if query == "慢":
        raise httpx.ReadTimeout("读取超时", request=request)
    if query == "故障":
        return httpx.Response(503, json={"detail": "暂不可用"})
    if query == "空":
        return httpx.Response(200, json={"items": []})
    if query == "错型":
        return httpx.Response(200, json={"items": "接口"})
    if query == "缺键":
        return httpx.Response(200, json={})
    return httpx.Response(200, json={"items": [query], "page": request.url.params["page"]})


def search(client: httpx.Client, word: str) -> list[str]:
    response = client.post("/search", params={"page": 1}, json={"query": word})
    response.raise_for_status()
    return SearchResponse.model_validate(response.json()).items


if __name__ == "__main__":
    transport = httpx.MockTransport(simulate)
    with httpx.Client(base_url="https://demo.invalid", timeout=3, transport=transport) as client:
        for term in ("接口", "空", "错型", "缺键", "慢", "故障"):
            try:
                print(search(client, term))
            except httpx.TimeoutException:
                print("请求超时")
            except httpx.HTTPStatusError as exc:
                print("状态码", exc.response.status_code)
            except ValidationError as exc:
                issue = exc.errors()[0]
                print(issue["loc"], issue["type"])
