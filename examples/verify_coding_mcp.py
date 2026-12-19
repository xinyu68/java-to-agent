"""研发证据服务。仅在进程内读取课堂契约、日志片段、变更与临时 SQLite 账本。"""
import asyncio
from contextlib import closing
from typing import Literal

from mcp import Client
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from coding.receipts.contract import classroom


class Evidence(BaseModel):
    source: str
    rows: list[str]


def make_server():
    server = MCPServer("evidence-lab", log_level="WARNING")

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_spec(topic: Literal["history", "receipts"]) -> Evidence:
        """查教学需求及接口契约的摘要。"""
        if topic == "history":
            rows = ["GET /tasks", "owner before limit", "created DESC, id DESC"]
        else:
            rows = ["J1: A17, A18", "v2: items[{order_id,ticket_id}]"]
        return Evidence(source="spec", rows=rows)

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_trace(task: Literal["J1"]) -> Evidence:
        """查给定课堂任务的日志片段，不能提供文件名。"""
        return Evidence(source="trace", rows=[task, "receipts: T-1002,T-1001", "UI: A17=T-1002"])

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_ledger(task: Literal["J1"]) -> Evidence:
        """按服务端绑定的用户与课堂任务只读查账，不接受 SQL。"""
        with closing(classroom()) as db:
            rows = db.execute(
                "SELECT order_id, ticket_id FROM ledger WHERE owner=? AND task=? ORDER BY order_id",
                ("alice", task),
            ).fetchall()
        return Evidence(source="ledger", rows=[f"{order}={ticket}" for order, ticket in rows])

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_change(task: Literal["J1"]) -> Evidence:
        """返回合成变更记录，供读者与真实代码区分。"""
        return Evidence(source="sample_diff", rows=[task, "+ dict(zip(orders, receipts))"])

    return server


async def verify():
    requests = {
        "read_spec": {"topic": "receipts"}, "read_trace": {"task": "J1"},
        "read_ledger": {"task": "J1"}, "read_change": {"task": "J1"},
    }
    async with Client(make_server()) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert names == set(requests)
        for name, args in requests.items():
            result = await client.call_tool(name, args)
            assert not result.is_error
            item = Evidence.model_validate(result.structured_content)
            print(item.source, item.rows)
            if name == "read_ledger":
                assert item.rows == ["A17=T-1001", "A18=T-1002"]
        denied = await client.call_tool("read_ledger", {"task": "J3"})
        assert denied.is_error
        print("J3 rejected")


if __name__ == "__main__":
    asyncio.run(verify())
