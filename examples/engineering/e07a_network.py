"""只监听 IPv4 回环地址，演示一次 HTTP/1.1 请求。"""

import json
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


# region service
class DocumentHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        found = self.path == "/docs/7"
        data = {"title": "接口"} if found else {"detail": "不存在"}
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200 if found else 404)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # 课堂输出只展示客户端读取的内容


@contextmanager
def local_api() -> Iterator[int]:
    with ThreadingHTTPServer(("127.0.0.1", 0), DocumentHandler) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,))
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


# endregion service


# region wire
def read_document(port: int, doc_id: int) -> tuple[str, int, dict]:
    request = f"GET /docs/{doc_id} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    raw = bytearray()
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(request.encode("ascii"))
        while part := sock.recv(7):
            raw.extend(part)
    head, body = bytes(raw).split(b"\r\n\r\n", 1)
    status, *fields = head.decode("iso-8859-1").split("\r\n")
    headers = {k.lower(): v.strip() for k, v in (line.split(":", 1) for line in fields)}
    if len(body) != int(headers["content-length"]):
        raise ValueError("正文长度与声明不符")
    return status, len(body), json.loads(body)


# endregion wire


if __name__ == "__main__":
    with local_api() as bound:
        for key in (7, 99):
            print(*read_document(bound, key))
