"""一份脚本同时启动本机文档服务和只有一条连接的客户端。"""

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

received = []


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        received.append(self.path)
        if self.path == "/docs/7":
            status = 200
            body = '{"title": "接口"}'.encode("utf-8")
        else:
            status = 404
            body = b"{}"
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def observe(client):
    with client.stream("GET", "/docs/7") as stream:
        print("第一份", stream.status_code)
        try:
            client.get("/docs/99")
        except httpx.PoolTimeout:
            print("第二次等待连接超时")
        print("此时服务收到", received.copy())
        print("读完正文", "".join(stream.iter_text()))

    print("再次请求", client.get("/docs/99").status_code)
    print("最后服务收到", received.copy())


def main():
    limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
    timeout = httpx.Timeout(3.0, pool=0.05)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,))
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            with httpx.Client(
                base_url=url, limits=limits, timeout=timeout, trust_env=False
            ) as client:
                observe(client)
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
