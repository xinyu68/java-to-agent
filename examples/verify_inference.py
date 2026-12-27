"""无权重默认入口。启动临时本机服务，用 HTTP 复查回放、流式与错误路径。"""

from inference_lab.bench import body, one, running
from inference_lab.engine import kv_bytes, load


def verify():
    model = load()
    with running(model) as client:
        print(client.get("/health").raise_for_status().json())
        print(client.get("/v1/models").json()["data"][0]["id"])
        request = body(model.name, stream=False)
        answer = client.post("/v1/chat/completions", json=request).raise_for_status().json()
        stream = one(client, body(model.name))
        assert stream["text"] == answer["choices"][0]["message"]["content"] == "本地回放完成"
        assert stream["usage"] is None
        print(stream["text"], stream["usage"])
        for override, expected in [
            ({"model": "not-loaded"}, 404), ({"max_tokens": 0}, 422),
            ({"messages": [{"role": "user", "content": "文" * 510}]}, 422),
        ]:
            code = client.post("/v1/chat/completions", json=request | override).status_code
            print(code)
            assert code == expected
    print("配置估算", kv_bytes(27), kv_bytes(34))


if __name__ == "__main__":
    verify()
