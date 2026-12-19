"""演示只读快照与权限复核。单一知识库只发布一套规则。"""

import re
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Block:
    key: str
    parent: str
    version: int
    tenant: str
    role: str
    start: datetime
    end: datetime | None
    text: str


# region publish
def publish(active_version, expected, staged):
    rows = tuple(staged)
    if not expected or len(rows) != len(expected) or {r.key for r in rows} != expected:
        raise ValueError("片段清单不符")
    for row in rows:
        if row.version != active_version + 1 or not row.text.strip():
            raise ValueError("版本或内容不符")
        if not row.tenant or not row.role or not row.parent:
            raise ValueError("归属不完整")
        if row.start.utcoffset() is None or (row.end and row.end.utcoffset() is None):
            raise ValueError("应用时间需要时区")
        if row.end is not None and row.start >= row.end:
            raise ValueError("有效期异常")
    return active_version + 1, rows
# endregion publish


# region scope
def expand(snapshot, key, tenant, roles, at):
    version, rows = snapshot
    visible = [
        r for r in rows
        if r.tenant == tenant and r.role in roles and r.version == version
        and r.start <= at and (r.end is None or at < r.end)
    ]
    hit = next((r for r in visible if r.key == key), None)
    if hit is None:
        return []
    return [r.text for r in visible if r.parent == hit.parent and r.role == hit.role]
# endregion scope


# region codes
def codes(question):
    return set(re.findall(r"(?<![A-Za-z0-9_])R[0-9]{2}(?![A-Za-z0-9_])", question))
# endregion codes
