"""只用本机服务，观察一个尚未消费的流式响应如何占用连接池。"""

import httpx
from e07a_network import local_api


def observe() -> list[str]:
    events = []
    limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    timeout = httpx.Timeout(3.0, pool=0.05)
    with (
        local_api() as port,
        httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, limits=limits, timeout=timeout
        ) as client,
    ):
        with client.stream("GET", "/docs/7") as stream:
            stream.raise_for_status()
            try:
                client.get("/docs/99")
            except httpx.PoolTimeout:
                events.append("等待连接池超时")
            events.append("".join(stream.iter_text()))
        events.append(str(client.get("/docs/99").status_code))
    return events


if __name__ == "__main__":
    print(*observe(), sep="\n")
