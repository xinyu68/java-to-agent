"""可选真实推理。只加载指定目录的发布文件，无自动下载，不发送外部请求。"""

import json
import os

from inference_lab.bench import batch, body, one, running
from inference_lab.engine import REVISION, load


def measure(variant, folder=None):
    model = load(variant, folder)
    with running(model) as client:
        health = client.get("/health").raise_for_status().json()
        if health["source"] != "onnx-cpu":
            raise ValueError("回放不能计入推理测量")
        warmup = one(client, body(model.name))
        nonstream = client.post("/v1/chat/completions", json=body(model.name, stream=False))
        assert nonstream.raise_for_status().json()["choices"][0]["message"]["content"] == warmup["text"]
        return {
            "version": REVISION, "file_bytes": model.size, "health": health,
            "groups": [batch(client, model.name, padding=pad, parallel=n)
                       for pad, n in [(0, 1), (96, 1), (0, 2)]],
        }


if __name__ == "__main__":
    data = measure(os.getenv("LAB_VARIANT", "int8"), os.getenv("LAB_MODEL_DIR"))
    print(json.dumps(data, ensure_ascii=False, indent=2))
