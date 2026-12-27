"""给本地 JDK 8 服务发布只读快照，传递版本与 traceparent。"""

import asyncio
import csv
import os
from io import StringIO
from pathlib import Path
from uuid import uuid4

import httpx
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from . import ledger


def publish(db: Path) -> str:
    # 发布前已经校验，六个字段都不含逗号、引号或换行。
    version = uuid4().hex
    target = db.parent / "reconcile.csv"
    temp = target.with_suffix(f".{version}.tmp")
    try:
        with temp.open("w", encoding="utf-8", newline="") as out:
            out.write(version + "\n")
            writer = csv.DictWriter(out, fieldnames=ledger.FIELDS)
            writer.writeheader()
            writer.writerows(ledger.rows(db, None, "23:59"))
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return version


# region client
def reader(url: str, version: str, *, task_id="", record=None):
    parent = {}
    TraceContextTextMapPropagator().inject(parent)

    def business(order: str, at: str, tenant: str) -> list[dict]:
        if tenant != "demo-a":
            raise PermissionError("课堂服务只接受 demo-a")
        headers = {"X-Demo-Key": tenant, "X-Snapshot": version, **parent}
        if task_id:
            headers["X-Investigation-Id"] = task_id
        try:
            response = httpx.get(
                f"{url}/business/{order}",
                params={"at": at},
                headers=headers,
                timeout=httpx.Timeout(1.5, connect=0.5),
                trust_env=False,
            )
            response.raise_for_status()
            if task_id and response.headers.get("X-Investigation-Id") != task_id:
                raise ValueError("业务回执任务号错配")
            rows = csv.DictReader(StringIO(response.text))
            if rows.fieldnames != ledger.FIELDS:
                raise ValueError("业务回执列不完整")
            result = []
            for row in rows:
                if (
                    row["order_id"] != order
                    or row["side"] != "business"
                    or ledger.minute(row["visible"]) > ledger.minute(at)
                ):
                    raise ValueError("业务回执范围不匹配")
                row["cents"] = int(row["cents"])
                result.append(row)
            if record:
                record("java:http_200")
            return result
        except (httpx.HTTPError, ValueError, TypeError, csv.Error) as exc:
            if record:
                if isinstance(exc, httpx.HTTPStatusError):
                    record(f"java:http_{exc.response.status_code}")
                elif isinstance(exc, httpx.TimeoutException):
                    record("java:timeout")
                elif isinstance(exc, httpx.RequestError):
                    record("java:transport")
                else:
                    record("java:invalid_receipt")
            raise TimeoutError("业务服务未返回可信快照") from exc

    return business


# endregion client


def via_mcp(db, business_reader, *, record=None):
    from .mcp_tools import read_business

    def query(order, at, tenant):
        if record:
            record("mcp:business")
        try:
            rows = asyncio.run(read_business(db, order, at, tenant, business_reader))
        except TimeoutError:
            if record:
                record("mcp:unavailable")
            raise
        if record:
            record("mcp:ok")
        return rows

    return query
