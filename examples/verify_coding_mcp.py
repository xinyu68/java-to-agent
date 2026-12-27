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
    topic: Literal["history", "receipts"]
    task: Literal["J1"] | None = None
    rows: list[str]


# region evidence
def compare(spec, trace, ledger):
    if not (trace.source == "trace" and ledger.source == "ledger"
            and trace.task == ledger.task == "J1" and trace.topic == ledger.topic == "receipts"):
        raise ValueError("任务或证据来源不一致")
    shown = [row.removeprefix("UI: ") for row in trace.rows if row.startswith("UI: ")]
    expected = dict(row.split("=", 1) for row in ledger.rows)
    wrong = []
    for item in shown:
        order, ticket = item.split("=", 1)
        if order not in expected:
            raise ValueError("账本不完整")
        if ticket != expected[order]:
            wrong.append(order)
    verified = (spec.source == "spec" and spec.topic == "receipts"
                and spec.task == trace.task and "v2: items[{order_id,ticket_id}]" in spec.rows)
    return wrong, "规格 v2" if verified else "规格待核实"
# endregion evidence


def make_server():
    server = MCPServer("evidence-lab", log_level="WARNING")

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_spec(topic: Literal["history", "receipts"]) -> Evidence:
        """查教学需求及接口契约的摘要。"""
        if topic == "history":
            rows = ["GET /tasks", "owner before limit", "created DESC, id DESC"]
        else:
            rows = ["J1: A17, A18", "v2: items[{order_id,ticket_id}]"]
        return Evidence(source="spec", topic=topic, task="J1" if topic == "receipts" else None, rows=rows)

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_trace(task: Literal["J1"]) -> Evidence:
        """查给定课堂任务的日志片段，不能提供文件名。"""
        return Evidence(source="trace", topic="receipts", task=task,
                        rows=[task, "receipts: T-1002,T-1001", "UI: A17=T-1002"])

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_ledger(task: Literal["J1"]) -> Evidence:
        """按服务端绑定的用户与课堂任务只读查账，不接受 SQL。"""
        with closing(classroom()) as db:
            rows = db.execute(
                "SELECT order_id, ticket_id FROM ledger WHERE owner=? AND task=? ORDER BY order_id",
                ("alice", task),
            ).fetchall()
        return Evidence(source="ledger", topic="receipts", task=task,
                        rows=[f"{order}={ticket}" for order, ticket in rows])

    @server.tool(annotations=ToolAnnotations(read_only_hint=True))
    def read_change(task: Literal["J1"]) -> Evidence:
        """返回合成变更记录，供读者与真实代码区分。"""
        return Evidence(source="sample_diff", topic="receipts", task=task,
                        rows=[task, "+ dict(zip(orders, receipts))"])

    return server


async def verify():
    requests = {
        "read_spec": {"topic": "receipts"}, "read_trace": {"task": "J1"},
        "read_ledger": {"task": "J1"}, "read_change": {"task": "J1"},
    }
    async with Client(make_server()) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert names == set(requests)
        reports = {}
        for name, args in requests.items():
            result = await client.call_tool(name, args)
            assert not result.is_error
            item = Evidence.model_validate(result.structured_content)
            reports[name] = item
            print(item.source, item.rows)
            if name == "read_ledger":
                assert item.rows == ["A17=T-1001", "A18=T-1002"]
        denied = await client.call_tool("read_ledger", {"task": "J3"})
        assert denied.is_error
        print("J3 rejected")
        other = await client.call_tool("read_spec", {"topic": "history"})
        history = Evidence.model_validate(other.structured_content)
        for spec, status in [(history, "规格待核实"), (reports["read_spec"], "规格 v2")]:
            result = compare(spec, reports["read_trace"], reports["read_ledger"])
            assert result == (["A17"], status)
            print(spec.topic, *result)


if __name__ == "__main__":
    asyncio.run(verify())
