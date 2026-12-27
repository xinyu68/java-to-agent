import pytest
from fastapi.testclient import TestClient

from inference_lab.bench import body, one
from inference_lab.engine import Local, checked, kv_bytes, load
from inference_lab.service import create_app
from verify_inference import verify


def test_no_weights_and_offline_service():
    verify()


def test_missing_and_changed(tmp_path):
    with pytest.raises(FileNotFoundError):
        Local(tmp_path, "int8")
    with pytest.raises(ValueError):
        Local(tmp_path, "other")
    (tmp_path / "config.json").write_text("{}", "utf8")
    with pytest.raises(ValueError, match="不一致"):
        checked(tmp_path, "config.json")


def test_size():
    assert kv_bytes(27) == 1244160
    assert kv_bytes(34) == 1566720
    assert kv_bytes(4096, requests=2) == 360 * 1024 ** 2
    assert kv_bytes(4096, item_bytes=2) == 90 * 1024 ** 2
    for invalid in [0, -1, 4.5]:
        with pytest.raises(ValueError):
            kv_bytes(invalid)


@pytest.mark.parametrize("override", [
    {"temperature": 1.0}, {"max_tokens": 49}, {"max_tokens": True}, {"messages": []},
    {"stream": "false"}, {"messages": [{"role": "system", "content": "hi"}]},
    {"messages": [{"role": "user", "content": " "}]}, {"tools": []},
])
def test_reject_unknown_capability(override):
    model = load()
    with TestClient(create_app(model)) as client:
        result = client.post("/v1/chat/completions", json=body(model.name) | override)
        assert result.status_code == 422


def test_partial_and_actual_versus_replay():
    model = load()
    with TestClient(create_app(model)) as client:
        assert one(client, body(model.name) | {"max_tokens": 1})["text"] == "本地"
        response = client.post("/v1/chat/completions",
                               json=body(model.name, stream=False) | {"max_tokens": 1})
        assert response.json()["choices"][0]["finish_reason"] == "length"
        assert response.json()["usage"] is None

def test_probes_are_read_only_until_model_found():
    import httpx

    from try_local_provider import compatible, fixture, ollama

    calls = []

    def track(request):
        calls.append(request.method)
        return fixture(request)

    with httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(track)) as api:
        for probe in (compatible, ollama):
            with pytest.raises(LookupError):
                probe(api, "absent")
        assert calls == ["GET", "GET"]
        assert compatible(api, "demo:local") == "演示回答"
        assert ollama(api, "demo:local") == ("演示回答", None, None)


def test_workshop_compatible():
    from try_local_provider import compatible

    with TestClient(create_app(load())) as client:
        assert compatible(client, "lab-replay") == "本地回放完成"
