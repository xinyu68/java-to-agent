"""一次读查询只接受从服务端获得的 owner，游标本身不授予任何权限。"""
from sqlalchemy import select, tuple_

from production.jobs import jobs


class InvalidCursor(ValueError):
    """无法在当前身份的可见范围内解析锚点。"""


def list_tasks(store, owner: str, limit: int = 2, cursor: str | None = None):
    if not 1 <= limit <= 50:
        raise ValueError("limit 超出范围")
    c = jobs.c
    fields = (c.id.label("task_id"), c.created, c.status)
    query = select(*fields).where(c.owner == owner)
    with store.engine.connect() as db:
        if cursor is not None:
            boundary = db.execute(
                select(c.created, c.id).where(c.owner == owner, c.id == cursor)
            ).one_or_none()
            if boundary is None:
                raise InvalidCursor
            query = query.where(tuple_(c.created, c.id) < tuple(boundary))
        page = query.order_by(c.created.desc(), c.id.desc()).limit(limit + 1)
        rows = db.execute(page).mappings().all()

    items = [dict(row) for row in rows[:limit]]
    next_cursor = items[-1]["task_id"] if len(rows) > limit else None
    return {"items": items, "next_cursor": next_cursor}
