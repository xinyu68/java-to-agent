"""用 HTTPX 传输替身检查路径和业务状态。每个场景只发出一条模拟请求。"""

import httpx
from pydantic import BaseModel, ValidationError


class DocumentResponse(BaseModel):
    title: str


def lookup_title(client, key):
    try:
        response = client.get(f"/docs/{key}")
    except httpx.ReadTimeout as exc:
        raise TimeoutError("读取文档超时") from exc

    if response.status_code == 404:
        return None
    response.raise_for_status()
    return DocumentResponse.model_validate(response.json()).title


def enrich(doc_id, lookup):
    try:
        title = lookup(doc_id)
    except TimeoutError:
        return {"state": "retry"}
    if title is None:
        return {"state": "missing"}
    return {"state": "ok", "title": title}


def simulate(case):
    calls = []

    def handle(request):
        calls.append((request.method, request.url.path))
        assert request.method == "GET"
        assert request.url.path == "/docs/9"
        if case == "超时":
            raise httpx.ReadTimeout("没有读到文档", request=request)
        if case == "空值":
            return httpx.Response(200, json={"title": None})
        return httpx.Response(case, json={"title": "指南"})

    transport = httpx.MockTransport(handle)
    with httpx.Client(base_url="https://demo.invalid", transport=transport) as client:

        def lookup(key):
            return lookup_title(client, key)

        try:
            result = enrich(9, lookup)
        except httpx.HTTPStatusError as exc:
            result = f"HTTPStatusError {exc.response.status_code}"
        except ValidationError as exc:
            result = f"ValidationError {exc.errors()[0]['loc'][0]}"

    assert calls == [("GET", "/docs/9")]
    print(case, result, calls)


if __name__ == "__main__":
    for case in [200, 404, "超时", 503, "空值"]:
        simulate(case)
