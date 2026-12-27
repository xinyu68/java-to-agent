"""默认只验证本地样本。选择已部署模型后可以探测本机回环服务。"""

import os

import httpx

from inference_lab.engine import QUESTION


# region ollama
def ollama(client, name):
    models = client.get("/api/tags").raise_for_status().json()["models"]
    if name not in {item["name"] for item in models}:
        raise LookupError("本机列表中没有该模型，未发起生成")
    payload = {
        "model": name, "stream": False,
        "messages": [{"role": "user", "content": QUESTION}],
        "options": {"temperature": 0, "num_predict": 16},
    }
    data = client.post("/api/chat", json=payload).raise_for_status().json()
    if not data.get("done") or not data["message"]["content"].strip():
        raise ValueError("没有得到完整的非空回答")
    return data["message"]["content"], data.get("prompt_eval_count"), data.get("eval_count")
# endregion ollama


# region compatible
def compatible(client, name):
    models = client.get("/v1/models").raise_for_status().json()["data"]
    if name not in {item["id"] for item in models}:
        raise LookupError("模型名未出现在服务列表中")
    payload = {
        "model": name, "stream": False, "max_tokens": 16,
        "messages": [{"role": "user", "content": QUESTION}],
    }
    data = client.post("/v1/chat/completions", json=payload).raise_for_status().json()
    answer = data["choices"][0]["message"]["content"]
    if not answer.strip():
        raise ValueError("返回空正文")
    return answer
# endregion compatible


def fixture(request):
    samples = {
        "/api/tags": {"models": [{"name": "demo:local"}]},
        "/api/chat": {"done": True, "message": {"content": "演示回答"}},
        "/v1/models": {"data": [{"id": "demo:local"}]},
        "/v1/chat/completions": {"choices": [{"message": {"content": "演示回答"}}]},
    }
    return httpx.Response(200, json=samples[request.url.path])


if __name__ == "__main__":
    mode = os.getenv("LAB_PROVIDER", "fixture")
    if mode == "fixture":
        with httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(fixture),
                          trust_env=False) as sandbox:
            print("协议回放", ollama(sandbox, "demo:local"), compatible(sandbox, "demo:local"))
    else:
        port, probe = {"ollama": (11434, ollama), "workshop": (8040, compatible),
                       "vllm": (8000, compatible)}[mode]
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False) as api:
            print(mode, probe(api, os.environ["LAB_MODEL"]))
