"""独立子进程回放三个 JSON-RPC 请求。只用固定教学数据，输出可供网页复现。"""
import asyncio
import json
import sys
from pathlib import Path


async def capture():
    meta = {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "lab-reader", "version": "1.0"},
    }
    methods = [
        ("server/discover", {}),
        ("tools/list", {}),
        ("tools/call", {"name": "query_delivery", "arguments": {"order_id": "A17"}}),
    ]
    requests = [{"jsonrpc": "2.0", "id": i, "method": method, "params": {"_meta": meta, **args}}
                for i, (method, args) in enumerate(methods, 1)]
    command = [sys.executable, "-X", "utf8", str(Path(__file__).with_name("main_mcp.py")), "--stdio"]
    proc = await asyncio.create_subprocess_exec(
        *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE)
    frames = []
    try:
        async with asyncio.timeout(30):
            for request in requests:
                proc.stdin.write((json.dumps(request) + "\n").encode())
                await proc.stdin.drain()
                while line := await proc.stdout.readline():
                    reply = json.loads(line)
                    if reply.get("id") == request["id"]:
                        if "result" not in reply:
                            raise ValueError(reply["error"])
                        frames.append({"method": request["method"], "request": request, "response": reply})
                        break
                else:
                    raise EOFError("没有收到完整的 MCP 响应")
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except TimeoutError:
            proc.kill()
            await proc.wait()
    return frames


if __name__ == "__main__":
    print(json.dumps(asyncio.run(capture()), ensure_ascii=False, indent=2))
