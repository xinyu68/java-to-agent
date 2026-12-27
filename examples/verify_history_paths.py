"""只在临时 SQLite 里记录实际查询、计划、跨页缓存与响应校验，默认离线。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.exceptions import ResponseValidationError
from fastapi.testclient import TestClient
from sqlalchemy import event, insert

from coding.history.api import history_app
from coding.history.fixtures import example_store
from coding.history.query import InvalidCursor, list_tasks
from production.jobs import jobs
from verify_history import ALICE


# region count
def capture(store, cursor):
    seen = []

    def collect(conn, db_cursor, statement, params, context, many):
        if statement.lstrip().upper().startswith("SELECT"):
            seen.append((statement, params))

    event.listen(store.engine, "before_cursor_execute", collect)
    try:
        page = list_tasks(store, "alice", 2, cursor)
        return [r["task_id"][-2:] for r in page["items"]], seen
    except InvalidCursor:
        return "拒绝", seen
    finally:
        event.remove(store.engine, "before_cursor_execute", collect)


def counts(store):
    for anchor, expected, total in [(None, ["03", "02"], 1), (2, ["01"], 2), (8, "拒绝", 1)]:
        cursor = f"{anchor:032x}" if anchor else None
        value, statements = capture(store, cursor)
        assert value == expected and len(statements) == total
        print("锚点", anchor, "查询", len(statements), value)
# endregion count


# region explain
def plans(store):
    with store.engine.begin() as db:
        db.execute(insert(jobs), [
            dict(id=f"{n:032x}", owner="other", key=f"task-{n}", created=n,
                 status="SUCCEEDED", version="sample", body={}, carrier={})
            for n in range(100, 10100)
        ])
        db.exec_driver_sql("DROP INDEX ix_history")

    for indexed in (False, True):
        if indexed:
            with store.engine.begin() as db:
                db.exec_driver_sql("CREATE INDEX ix_history ON investigation_jobs "
                                   "(owner, created DESC, id DESC)")
        rows, statements = capture(store, f"{3:032x}")
        assert rows == ["02", "01"]
        sql, params = statements[-1]
        with store.engine.connect() as db:
            result = db.exec_driver_sql("EXPLAIN QUERY PLAN " + sql, params)
            print("有复合索引", indexed, rows, [r[3] for r in result])
# endregion explain


# region cache
def cache_order(store):
    tail = f"{2:032x}"
    for cursors in ((None, tail), (tail, None)):
        cache = {}
        for cursor in cursors:
            key = ("alice", 2, cursor)
            if key not in cache:
                ids, _ = capture(store, cursor)
                cache[key] = tuple(ids)
        first, second = cache["alice", 2, None], cache["alice", 2, tail]
        assert first == ("03", "02") and second == ("01",)
        print("先取", "续页" if cursors[0] else "首页", first, second)
# endregion cache


# region output
def invalid_response(store):
    app = history_app(store)

    def broken(*args):
        page = list_tasks(*args)
        del page["items"][0]["status"]
        return page

    with patch("coding.history.api.list_tasks", side_effect=broken):
        with TestClient(app) as api:
            try:
                api.get("/tasks", headers=ALICE)
            except ResponseValidationError as exc:
                loc = exc.errors()[0]["loc"]
                assert loc == ("response", "items", 0, "status")
                print("响应缺字段", loc)
            else:
                raise AssertionError("缺少 status 却未报错")
        with TestClient(app, raise_server_exceptions=False) as api:
            invalid = api.get("/tasks", headers=ALICE)
            request = api.get("/tasks?limit=0", headers=ALICE)
            assert (invalid.status_code, request.status_code) == (500, 422)
            print("输出错误", invalid.status_code, "输入错误", request.status_code)
# endregion output


def verify(folder):
    store = example_store(folder / "history.db")
    try:
        counts(store)
        invalid_response(store)
        cache_order(store)
        plans(store)
    finally:
        store.engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(directory))
