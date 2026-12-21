"""把两个 ASGI 服务放进独立子进程。端口由操作系统分配。"""
import multiprocessing
import socket
import threading
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

import httpx

from .protocol import CARD, client


def serve(listener, stop, config):
    import uvicorn

    from .service import build

    server = uvicorn.Server(uvicorn.Config(build(**config), log_level="error", access_log=False))

    def wait():
        stop.wait()
        server.should_exit = True

    threading.Thread(target=wait, daemon=True).start()
    server.run(sockets=[listener])


@dataclass(frozen=True)
class Cluster:
    trade: str
    policy: str
    alice: str
    bob: str
    internal: str
    folder: Path


@contextmanager
def cluster():
    ctx = multiprocessing.get_context("spawn")
    with TemporaryDirectory() as folder, ExitStack() as stack:
        sockets, urls, workers = {}, {}, []
        for name in ("trade", "policy"):
            sock = stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 0))
            sockets[name] = sock
            urls[name] = f"http://127.0.0.1:{sock.getsockname()[1]}"
        lab = Cluster(urls["trade"], urls["policy"], token_urlsafe(), token_urlsafe(),
                      token_urlsafe(), Path(folder))
        stop = ctx.Event()
        try:
            for name, peer in [("trade", lab.policy), ("policy", lab.trade)]:
                front = name == "trade"
                config = dict(
                    role=name, origin=urls[name], peer=peer, path=lab.folder / f"{name}.db",
                    principals={lab.alice: "alice", lab.bob: "bob"} if front
                    else {lab.internal: "trade"},
                    service_key=lab.internal if front else None,
                )
                proc = ctx.Process(target=serve, args=(sockets[name], stop, config))
                proc.start()
                workers.append(proc)
            deadline = time.monotonic() + 30
            with client() as http:
                for url in urls.values():
                    while True:
                        if time.monotonic() > deadline or any(not p.is_alive() for p in workers):
                            raise RuntimeError("请检查两个回环服务的启动日志")
                        try:
                            if http.get(url + CARD, timeout=0.5).is_success:
                                break
                        except httpx.TransportError:
                            pass
                        time.sleep(0.05)
            yield lab
        finally:
            stop.set()
            for proc in workers:
                proc.join(6)
                if proc.is_alive():
                    proc.terminate()
                    proc.join(5)
                proc.close()
