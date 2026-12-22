from unittest.mock import Mock

import httpx
import pytest
from pydantic import BaseModel, ValidationError


# region unit
def enrich(doc_id: int, lookup) -> dict:
    try:
        title = lookup(doc_id)
    except TimeoutError:
        return {"state": "retry"}
    if title is None:
        return {"state": "missing"}
    return {"state": "ok", "title": title}


def test_success():
    lookup = Mock(return_value="指南")
    assert enrich(7, lookup) == {"state": "ok", "title": "指南"}
    lookup.assert_called_once_with(7)


def test_timeout():
    lookup = Mock(side_effect=TimeoutError)
    assert enrich(7, lookup) == {"state": "retry"}
    lookup.assert_called_once_with(7)


# endregion unit


# region lookup
class DocumentResponse(BaseModel):
    title: str


def lookup_title(client: httpx.Client, key: int) -> str | None:
    try:
        response = client.get(f"/docs/{key}")
    except httpx.ReadTimeout as exc:
        raise TimeoutError("读取文档超时") from exc
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return DocumentResponse.model_validate(response.json()).title


# endregion lookup


# region transport
@pytest.mark.parametrize("case", ["404", "timeout", "503"])
def test_enrich_over_http(case):
    calls = []

    def handle(request):
        calls.append((request.method, request.url.path))
        if case == "timeout":
            raise httpx.ReadTimeout("没有读到文档", request=request)
        return httpx.Response(int(case))

    with httpx.Client(
        base_url="https://demo.invalid", transport=httpx.MockTransport(handle)
    ) as client:
        def lookup(key):
            return lookup_title(client, key)

        if case == "503":
            with pytest.raises(httpx.HTTPStatusError) as error:
                enrich(9, lookup)
            assert error.value.response.status_code == 503
        else:
            expected = "missing" if case == "404" else "retry"
            assert enrich(9, lookup) == {"state": expected}
    assert calls == [("GET", "/docs/9")]


# endregion transport


def test_timeout_keeps_client_error():
    def slow(request):
        raise httpx.ReadTimeout("没有读到文档", request=request)

    with httpx.Client(
        base_url="https://demo.invalid", transport=httpx.MockTransport(slow)
    ) as client:
        with pytest.raises(TimeoutError) as error:
            lookup_title(client, 9)
    assert isinstance(error.value.__cause__, httpx.ReadTimeout)
    assert error.value.__cause__.request.url.path == "/docs/9"


def test_null_title_is_not_missing():
    def invalid(request):
        return httpx.Response(200, json={"title": None})

    with httpx.Client(
        base_url="https://demo.invalid", transport=httpx.MockTransport(invalid)
    ) as client:
        with pytest.raises(ValidationError) as error:
            enrich(9, lambda key: lookup_title(client, key))
    assert error.value.errors()[0]["loc"] == ("title",)
