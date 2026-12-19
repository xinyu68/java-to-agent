import json

import httpx
import pytest

import try_qa_providers as qa
from model_lab.providers import URLS


@pytest.mark.parametrize("api", URLS)
def test_visible_only(api, monkeypatch):
    sent = []
    handler = qa.replay

    def capture(request):
        sent.append(json.loads(request.content))
        return handler(request)

    monkeypatch.setattr(qa, "replay", capture)
    assert qa.run(api, "bob") == "不可见"
    assert len(sent) == 1
    assert qa.run(api, "alice") == "接口查询支持分页。"
    assert len(sent) == 3
    assert sent[0] == sent[1]
    assert "接口查询支持分页。" not in json.dumps(sent[0], ensure_ascii=False)
    assert "接口查询支持分页。" in json.dumps(sent[2], ensure_ascii=False)


@pytest.mark.parametrize("api", URLS)
def test_no_second_action(api, monkeypatch):
    def repeat(request):
        return httpx.Response(200, json=qa.packet(api, "tool"))

    monkeypatch.setattr(qa, "replay", repeat)
    with pytest.raises(ValueError, match="逐字证据"):
        qa.run(api, "alice")
