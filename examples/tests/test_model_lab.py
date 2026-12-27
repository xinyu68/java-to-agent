"""同题同验收，传输层只在内存中运行。"""
import json
from base64 import b64decode

import httpx
import pytest
from pydantic import ValidationError

from model_lab.display import read_sample, sample
from model_lab.providers import URLS, ask, counts, parse, single_read
from model_lab.replay import QUESTIONS, packet, replay
from try_vision import Ticket, extract, payload, review, simulate


@pytest.mark.parametrize("api", URLS)
def test_wire_contract(api):
    def check(req):
        assert str(req.url) == URLS[api] and req.method == "POST"
        body = json.loads(req.content)
        assert body["model"] == "demo"
        if api == "anthropic":
            assert req.headers["x-api-key"] == "offline"
            assert req.headers["anthropic-version"] and "authorization" not in req.headers
            assert body["max_tokens"] > 0
            assert "store" not in body
        else:
            assert req.headers["authorization"] == "Bearer offline"
            assert "x-api-key" not in req.headers
            assert body["store"] is False
        tool, = body["tools"]
        if api == "chat":
            assert tool["type"] == "function"
            tool = tool["function"]
        assert tool["name"] == "read_document"
        schema = tool["input_schema" if api == "anthropic" else "parameters"]
        assert schema["required"] == ["doc_id"]
        assert schema["additionalProperties"] is False
        return replay(req)

    with httpx.Client(transport=httpx.MockTransport(check)) as client:
        def request(case, stream=False):
            return ask(client, api, "offline", "demo", QUESTIONS[case], stream=stream)

        plain = request("text")
        assert plain.state == "text" and plain.text == "已收到"
        assert plain.tokens == {"responses": (20, 4), "chat": (21, 4), "anthropic": (22, 4)}[api]
        tool = request("tool")
        assert (tool.state, tool.call_id, tool.doc_id) == ("tool", "c7", 7)
        assert request("refusal").state == "refusal"
        assert request("missing").tokens is None
        early = request("cut", True)
        assert early.state == "interrupted" and early.text == ""
        assert request("text", True).text == plain.text


@pytest.mark.parametrize("api", URLS)
def test_reject_unfinished_or_wrong_document(api):
    body = packet(api, "tool")
    with pytest.raises(ValueError, match="越过"):
        parse(api, body, expected_id=8)
    if api == "chat":
        body["choices"][0]["finish_reason"] = "length"
    elif api == "anthropic":
        body["stop_reason"] = "max_tokens"
    else:
        body["status"] = "incomplete"
    assert parse(api, body).state == "incomplete"


def test_refusal_precedes_tool():
    body = packet("responses", "tool")
    body["output"].extend(packet("responses", "refusal")["output"])
    assert parse("responses", body).state == "refusal"


@pytest.mark.parametrize("api", URLS)
def test_stream_ends_inside_json(api):
    def broken(request):
        return httpx.Response(200, content=b'data: {"type":')

    with httpx.Client(transport=httpx.MockTransport(broken)) as client:
        result = ask(client, api, "offline", "demo", "read", stream=True)
    assert result.state == "interrupted"
    assert result.text == ""


def test_dont_guess_or_coerce():
    assert counts("responses", {"usage": {"input_tokens": 1}}) is None
    assert counts("chat", {"usage": {"prompt_tokens": 0, "completion_tokens": 0}}) == (0, 0)
    with pytest.raises(ValueError):
        single_read([("c", "delete_document", '{"doc_id":7}')], "chat", 7)
    with pytest.raises(ValueError):
        single_read([("c", "read_document", {"doc_id": "7"})], "anthropic", 7)
    with pytest.raises(ValueError):
        single_read([("a", "read_document", '{"doc_id":7}')] * 2, "chat", 7)


def test_png_and_schema():
    content = payload("demo", sample())
    url = content["input"][0]["content"][1]["image_url"]
    assert url.startswith("data:image/png;base64,")
    assert b64decode(url.split(",", 1)[1], validate=True) == sample()
    schema = content["text"]["format"]["schema"]
    assert set(schema["required"]) == {"ticket", "count", "cents"}
    assert not schema["additionalProperties"]
    with pytest.raises(ValueError):
        read_sample(b"not an internal image")


def test_read_pixels_and_check_amount():
    with httpx.Client(transport=httpx.MockTransport(simulate)) as client:
        ok, faded = [extract(client, "demo", "offline", sample(f)) for f in (False, True)]
    assert (ok.ticket, ok.count, ok.cents) == ("072", 3, 1800)
    assert review(ok) == "通过本地规则"
    assert faded.cents == 1600
    assert review(faded) == "金额异常，复核"
    assert review(Ticket(ticket="072", count=None, cents=1200)) == "缺字段，复核"
    with pytest.raises(ValidationError):
        Ticket(ticket="072", count=3, cents="1800")


def test_vision_refusal():
    def reject(request):
        return httpx.Response(200, json=packet("responses", "refusal"))

    with httpx.Client(transport=httpx.MockTransport(reject)) as client:
        with pytest.raises(ValueError, match="refusal"):
            extract(client, "demo", "offline", sample())


def test_ticket_review_checks_both_amount_and_order():
    from labs.l08_ticket import review_for_order

    other = Ticket(ticket="073", count=3, cents=1800)
    assert review(other) == "通过本地规则"
    assert review_for_order(other, "072") == "票号不匹配，复核"
    assert review_for_order(other, "073") == "通过本地规则"
    assert review_for_order(Ticket(ticket="072", count=None, cents=1800), "072") == "缺字段，复核"
