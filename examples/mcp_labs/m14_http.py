import asyncio

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver import Context

if __package__:
    from .m13_stdio import query_delivery as lookup
    from .mid_local import local_http
else:
    from m13_stdio import query_delivery as lookup
    from mid_local import local_http


def measured_app(as_json, trace):
    server = MCPServer("wire-demo", log_level="WARNING")

    @server.tool()
    async def query_delivery(order_id: str, ctx: Context) -> dict[str, str]:
        """用一个进度事件观察传输方式。"""
        if not as_json:
            await ctx.report_progress(1, 2)
        return lookup(order_id)

    app = server.streamable_http_app(stateless_http=True, json_response=as_json)

    async def observe(scope, receive, send):
        headers = dict(scope.get("headers", []))
        if scope["type"] != "http" or headers.get(b"mcp-method") != b"tools/call":
            return await app(scope, receive, send)

        async def record(message):
            if message["type"] == "http.response.start":
                mime = dict(message["headers"])[b"content-type"]
                trace["type"] = mime.decode().split(";")[0]
            elif message["type"] == "http.response.body" and not message.get("more_body"):
                trace["ended"] = True
            await send(message)

        await app(scope, receive, record)

    return observe


def outcome(trace):
    if not trace.get("ended") or "reply" not in trace:
        return "未完成"
    return trace["reply"]


async def sample(as_json):
    trace = {}

    async def progress(current, total, message):
        trace["progress"] = current

    async with local_http(lambda base: measured_app(as_json, trace)) as base:
        async with Client(base + "/mcp") as client:
            result = await client.call_tool("query_delivery", {"order_id": "A17"},
                                            progress_callback=progress)
            if not result.is_error:
                trace["reply"] = result.structured_content["status"]
    return trace


async def main():
    for mode in (False, True):
        trace = await sample(mode)
        print(trace["type"], "末帧", trace.get("ended"), outcome(trace))
    print("只有进度", outcome({"ended": True, "progress": 1}))


if __name__ == "__main__":
    asyncio.run(main())
