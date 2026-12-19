"""用 HTTPX 的内存传输验证一次跨服务读取，不发出真实网络请求。"""
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order_id: str
    status: Literal["empty", "sent", "timeout"]


def delivery(client, order, trace):
    try:
        response = client.get("/delivery", params={"order_id": order},
                              headers={"X-Request-ID": trace}, timeout=1.0)
        response.raise_for_status()
        reply = Reply.model_validate_json(response.content)
    except httpx.TimeoutException:
        return "transport_timeout"
    except httpx.HTTPStatusError as exc:
        return f"http_{exc.response.status_code}"
    except httpx.RequestError:
        return "transport_error"
    except ValidationError:
        return "bad_payload"
    if reply.order_id != order:
        return "wrong_order"
    return reply.status


def fake_service(request):
    order = request.url.params["order_id"]
    assert request.headers["X-Request-ID"] == "case-7"
    if order == "D20":
        raise httpx.ReadTimeout("模拟读取超时", request=request)
    if order == "P40":
        return httpx.Response(200, json={"order_id": "A17", "status": "empty"})
    if order == "N00":
        return httpx.Response(503)
    state = "timeout" if order == "T30" else "empty"
    return httpx.Response(200, json={"order_id": order, "status": state})


if __name__ == "__main__":
    transport = httpx.MockTransport(fake_service)
    with httpx.Client(transport=transport, base_url="https://example.invalid") as api:
        for key in ("A17", "T30", "D20", "P40", "N00"):
            print(key, delivery(api, key, "case-7"))
