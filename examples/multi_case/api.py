"""通过 TestClient 练习 FastAPI，调用本进程的 MCP 服务，不连接真实账号。"""
from typing import Annotated

from fastapi import Depends, FastAPI
from mcp import Client

from agent.api import identity
from agent.domain import ANSWERS
from mcp_workshop.server import make_server

from .graph import Batch, build, run

app = FastAPI()


@app.post("/investigations")
async def investigate(batch: Batch, user: Annotated[str, Depends(identity)]):
    async with Client(make_server(user)) as client:
        rows = await run(build(client), batch)
    return [{"order": row["order"], "status": row["status"],
             "advice": ANSWERS.get(row["status"], "证据不足，暂停自动处理。"),
             "evidence": row["facts"]} for row in rows]
