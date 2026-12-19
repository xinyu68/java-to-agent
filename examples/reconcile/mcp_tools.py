"""课堂 MCP 服务固定绑定一个租户。只加载合成样本，临时回环端口用后关闭。"""

import asyncio
from typing import Literal

from mcp import Client
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mcp_workshop.local import endpoint

from . import ledger, rules
from .agent import valid_business


# region contract
class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,39}$")
    at: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class Result(Query):
    side: Literal["account", "business", "rules"]
    records: list[dict]


class ReadOnly(MCPServer):
    async def list_tools(self):
        tools = await super().list_tools()
        for tool in tools:
            tool.input_schema = Query.model_json_schema()
        return tools

    async def call_tool(self, name, arguments, context=None):
        try:
            args = Query.model_validate(arguments)
        except ValidationError as exc:
            raise ToolError("只接受订单号和同日查询时刻") from exc
        return await super().call_tool(name, args.model_dump(), context)


# endregion contract


# region server
def make_server(db, tenant="demo-a", day="2026-03-01", business_reader=None):
    server = ReadOnly("reconcile-read", version="1.0", log_level="WARNING")

    def lookup(side, order, at):
        items = ledger.rows(db, order, at, tenant)
        if not items:
            raise ToolError("无可见记录")
        if side == "rules":
            facts = ledger.compare(order, at, items, grace=rules.grace(tenant, day))
            code = rules.rule_for(facts["status"])
            doc = rules.by_code(code, tenant, day, db=db)
            rows = [doc] if doc else []
        elif side == "business" and business_reader is not None:
            scope = {"order": order, "at": at, "tenant": tenant}
            try:
                rows = business_reader(order, at, tenant)
                if not isinstance(rows, list) or not all(valid_business(r, scope) for r in rows):
                    raise ValueError("业务读数不可信")
                rows = [{k: row[k] for k in ledger.FIELDS} for row in rows]
            except Exception as exc:
                raise ToolError("业务读取失败，无法判定") from exc
        else:
            rows = [row for row in items if row["side"] == side]
        return Result(side=side, order=order, at=at, records=rows)

    def account(order: str, at: str) -> Result:
        """读取账户侧流水。"""
        return lookup("account", order, at)

    def business(order: str, at: str) -> Result:
        """读取业务侧流水。"""
        return lookup("business", order, at)

    def current(order: str, at: str) -> Result:
        """依据本地两侧快照查出对应规则。"""
        return lookup("rules", order, at)

    for fn, name in ((account, "account"), (business, "business"), (current, "rules")):
        server.add_tool(fn, name=name, annotations=ToolAnnotations(read_only_hint=True))
    return server


# endregion server


# region client
async def read(client, name, order, at):
    if name not in ("account", "business", "rules"):
        raise ValueError("工具不在白名单")
    args = Query(order=order, at=at)
    async with asyncio.timeout(5):
        reply = await client.call_tool(name, args.model_dump())
    if reply.is_error:
        raise ValueError("只读工具无法提供结果")
    result = Result.model_validate(reply.structured_content)
    if (result.order, result.at, result.side) != (order, at, name):
        raise ValueError("工具回执错配")
    return result.records


# endregion client


async def read_business(db, order, at, tenant, business_reader):
    server = make_server(db, tenant=tenant, business_reader=business_reader)
    try:
        async with endpoint(server) as url, Client(url) as client:
            return await read(client, "business", order, at)
    except Exception as exc:
        raise TimeoutError("未收到可信的业务回执") from exc


def reader(url):
    """只对本地课堂 demo-a 服务使用。同步调查图由工作线程运行。"""

    async def fetch(order, at):
        async with Client(url) as client:
            return await read(client, "business", order, at)

    def business(order, at, tenant):
        if tenant != "demo-a":
            raise PermissionError("工具服务仅绑定 demo-a")
        try:
            return asyncio.run(fetch(order, at))
        except Exception as exc:
            raise TimeoutError("未收到可信的业务回执") from exc

    return business


async def probe(db):
    from .agent import investigate

    async with endpoint(make_server(db)) as url:
        async with Client(url) as client:
            names = sorted(item.name for item in (await client.list_tools()).tools)
            assert names == ["account", "business", "rules"]
            tx = await read(client, "account", "REC-017", "10:05")
            assert [r["tx_id"] for r in tx] == ["TX-10086"]
            assert await read(client, "business", "REC-017", "10:05") == []
            docs = await read(client, "rules", "REC-017", "10:05")
            assert docs[0]["id"] == "R02-v1"
            for request in (
                {"order": "REC-099", "at": "10:05"},
                {"order": "REC-099", "at": "10:05", "tenant": "demo-b"},
            ):
                assert (await client.call_tool("account", request)).is_error
        result = await asyncio.to_thread(investigate, db, "REC-017", "10:12", business=reader(url))
        assert result["status"] == "matched"
        return names
