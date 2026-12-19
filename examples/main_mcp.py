"""PyCharm 右键启动 HTTP。独立客户端传 --stdio 时启动子进程。"""
import sys

from mcp_workshop.server import make_server

if __name__ == "__main__":
    server = make_server()
    if "--stdio" in sys.argv:
        server.run(transport="stdio")
    else:
        server.run(transport="streamable-http", host="127.0.0.1", port=8765,
                   streamable_http_path="/mcp", stateless_http=True, json_response=True)
