"""两个独立进程共用检查点。每次重新连接本机 MCP 服务，拒绝跨身份恢复。"""
import asyncio
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from mcp import Client

from agent.domain import READS, query_order
from agent.flow import build, config, initial
from mcp_workshop.local import endpoint
from mcp_workshop.reader import ReadFailure, discover, make_observer
from mcp_workshop.server import make_server


# region recover
async def investigate(folder, actor, decision=None, *, only=READS):
    # actor 是入口已认证的教学身份，不能从决定或模型参数中取。
    cfg = config("t1")
    path = folder / "tickets.db"
    async with AsyncSqliteSaver.from_conn_string(str(folder / "progress.db")) as saver:
        snapshot = await build(saver, path).aget_state(cfg)
        if decision is None:
            if snapshot.values or query_order(actor, "A17") == "not_found":
                raise PermissionError("不允许新建")
            request = initial("t1", actor, "A17", 20)
        else:
            old = snapshot.values
            if old.get("owner") != actor or query_order(actor, old["order"]) == "not_found":
                raise PermissionError("无权恢复")
            if decision not in ("approve", "reject") or old["status"] != "review" or not snapshot.interrupts:
                raise ValueError("没有匹配的待审批任务")
            request = Command(resume=decision)

        async with endpoint(make_server(actor, only=only)) as url, Client(url) as client:
            if set(READS).issubset(await discover(client)):
                observe = make_observer(actor, {name: client for name in READS})
                reads = []

                async def counted(state):
                    reads.append(state["action"])
                    return await observe(state)

                graph = build(saver, path, observer=counted)
                result = await graph.ainvoke(request, cfg)
                return result["status"], reads
        raise ReadFailure("missing_route")
# endregion recover


def count_tickets(folder):
    path = folder / "tickets.db"
    if not path.exists():
        return 0
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute("SELECT count(*) FROM tickets").fetchone()[0]


async def worker(folder, stage):
    if stage == "start":
        status, reads = await investigate(folder, "alice")
        assert status == "review" and reads == list(READS)
        print("进程一", status, "读取", len(reads))
        return
    try:
        await investigate(folder, "bob", "approve")
    except PermissionError as error:
        print("进程二 Bob", error, "工单", count_tickets(folder))
    else:
        raise AssertionError("不能跨身份批准")
    status, reads = await investigate(folder, "alice", "reject")
    print("进程二 Alice", status, "新增读取", len(reads), "工单", count_tickets(folder))
    assert status == "rejected" and not reads and count_tickets(folder) == 0


if __name__ == "__main__":
    if len(sys.argv) == 3:
        asyncio.run(worker(Path(sys.argv[1]), sys.argv[2]))
    else:
        with TemporaryDirectory() as root:
            for stage in ("start", "resume"):
                cmd = [sys.executable, "-B", __file__, root, stage]
                subprocess.run(cmd, check=True, timeout=60)
