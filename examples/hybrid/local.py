"""为跨语言回归启动独立的回环监听，Java 使用临时工作目录中的 H2。"""
import socket
import subprocess
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import httpx
import uvicorn

BUSINESS = Path(__file__).resolve().parent / "business" / "target" / "business.jar"


@contextmanager
def api_server(app):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        try:
            limit = monotonic() + 12
            while not server.started:
                if not thread.is_alive() or monotonic() > limit:
                    raise RuntimeError("本地 API 启动失败")
                sleep(0.02)
            yield address
        finally:
            server.should_exit = True
            thread.join()


def free_url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{sock.getsockname()[1]}"


@contextmanager
def java_server(root, python, *, address=None, jar=BUSINESS):
    if not jar.is_file():
        raise FileNotFoundError("请在 IDEA 的 Maven 面板对 hybrid/business 执行 package")
    address = address or free_url()
    port = int(address.rsplit(":", 1)[1])
    args = ["java", "-Dfile.encoding=UTF-8", "-jar", str(jar.resolve()),
            "--server.address=127.0.0.1", f"--server.port={port}", f"--hybrid.python.url={python}",
            "--spring.datasource.url=jdbc:h2:file:./data/local-tickets", "--spring.main.banner-mode=off"]
    with (root / "business.log").open("ab") as log:
        process = subprocess.Popen(args, cwd=root, stdout=log, stderr=subprocess.STDOUT)
        try:
            limit = monotonic() + 60
            with httpx.Client(base_url=address, trust_env=False, timeout=2,
                              headers={"X-Demo-Key": "demo-a"}) as client:
                while process.poll() is None and monotonic() < limit:
                    try:
                        reply = client.get("/delivery/T30")
                        if reply.status_code == 200 and reply.json().get("status") == "timeout":
                            break
                    except httpx.TransportError:
                        pass
                    sleep(0.1)
                else:
                    raise RuntimeError("本地 Java 业务服务未能启动")
            yield address
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
