"""在回环接口测量。计时不含加载和预热，吞吐按整批墙钟时间计算。"""

import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from statistics import median
from time import perf_counter

import httpx
import uvicorn

from .engine import QUESTION
from .service import create_app


@contextmanager
def running(engine):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        cfg = uvicorn.Config(create_app(engine), host="127.0.0.1", port=port,
                             log_level="error", timeout_keep_alive=30, ws="none")
        server = uvicorn.Server(cfg)
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            deadline = perf_counter() + 20
            while not server.started:
                if not worker.is_alive() or perf_counter() >= deadline:
                    raise RuntimeError("本机服务未就绪")
                time.sleep(0.01)
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60,
                              trust_env=False) as client:
                yield client
        finally:
            server.should_exit = True
            worker.join(timeout=20)
            if worker.is_alive():
                raise RuntimeError("服务仍在结束请求")


def body(model, question=QUESTION, stream=True):
    return {"model": model, "messages": [{"role": "user", "content": question}],
            "max_tokens": 16, "stream": stream}


# region measure
def one(client, request):
    start = perf_counter()
    first, done, stats = None, False, None
    parts = []
    with client.stream("POST", "/v1/chat/completions", json=request) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            if line == "data: [DONE]":
                done = True
                break
            frame = json.loads(line[6:])
            text = frame["choices"][0]["delta"].get("content", "")
            if text:
                if first is None:
                    first = perf_counter()
                parts.append(text)
            if "lab" in frame:
                stats = {"usage": frame["usage"], **frame["lab"]}
    stop = perf_counter()
    if first is None or not done or not stats:
        raise ValueError("没有正文或响应不完整")
    return {"first_ms": round((first - start) * 1000, 1),
            "total_ms": round((stop - start) * 1000, 1),
            "text": "".join(parts), **stats}
# endregion measure


# region batch
def batch(client, model, *, padding=0, parallel=1):
    question = "note " * padding + QUESTION
    request = body(model, question)
    with ThreadPoolExecutor(max_workers=parallel) as pool:
        start = perf_counter()
        results = list(pool.map(lambda _: one(client, request), range(4)))
        elapsed = perf_counter() - start
    generated = sum(r["usage"]["completion_tokens"] for r in results)
    return {
        "model": model, "parallel": parallel, "padding": padding,
        "first_ms": median(r["first_ms"] for r in results),
        "total_ms": median(r["total_ms"] for r in results),
        "output_per_second": round(generated / elapsed, 1),
        "answers_with_paris": sum("paris" in r["text"].lower() for r in results),
        "runs": results,
    }
# endregion batch
