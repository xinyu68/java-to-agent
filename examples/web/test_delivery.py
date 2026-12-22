"""先验证 HTTP 事件协议，再排查任务提交和重复扫描。"""

from itertools import islice

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import URL, create_engine, text

from web.f17_reader import Answer
from web.f17_sse import app
from web.f18_retry import build, prepare, recover


# region resume
def test_resume():
    answer = Answer()
    with TestClient(app) as client:
        # 只把前两帧交给接收器。这里模拟内容截断，实际 HTTP 响应已缓冲。
        lines = client.get("/events").iter_lines()
        for _ in range(2):
            frame = []
            for line in lines:
                frame.append(line)
                if line == "":
                    break
            answer.receive(frame)
        assert answer.parts == ["找到", "两篇"] and not answer.complete

        # 只记住较旧的游标 1，第二帧会被重放。
        replay = client.get("/events", headers={"Last-Event-ID": "1"})
        assert replay.status_code == 200 and "id: 2" in replay.text
        answer.receive(replay.iter_lines())
        assert answer.parts == ["找到", "两篇", "文档"] and answer.complete
        answer.receive(replay.iter_lines())
        assert len(answer.parts) == 3
        assert client.get("/events", headers={"Last-Event-ID": "4"}).status_code == 422
# endregion resume


def test_last_blank_line():
    answer = Answer()
    with TestClient(app) as client:
        lines = list(client.get("/events").iter_lines())
        assert lines[-1] == ""
        answer.receive(islice(lines, len(lines) - 1))
        assert len(answer.parts) == 3 and not answer.complete
        answer.receive(client.get("/events", headers={"Last-Event-ID": "3"}).iter_lines())
        assert answer.complete


@pytest.mark.parametrize("last, reason", [
    ('id: 3\nevent: chunk\ndata: {"text":"文档"}', "缺段"),
    ('id: 1\nevent: chunk\ndata: {"text":"另一段"}', "同号"),
    ('event: done\ndata: {"total":2}', "计数"),
    ('event: done\ndata: {"total":true}', "计数"),
    ('event: chunk\ndata: {"text":"无编号"}', "编号"),
])
def test_bad_frame(last, reason):
    answer = Answer(["找到"])
    with pytest.raises(ValueError, match=reason):
        answer.receive((last + "\n\n").splitlines())
    assert answer.parts == ["找到"] and not answer.complete


def test_replay_after_done(tmp_path):
    engine = create_engine(URL.create("sqlite", database=str(tmp_path / "jobs.db")))
    try:
        prepare(engine)
        with TestClient(build(engine), raise_server_exceptions=False) as client:
            assert client.post("/jobs").json() == {"job_id": 1}
            assert recover(engine) == [1]
            assert client.post("/jobs?doc_id=7&version=1").json() == {"job_id": 1}
            assert client.post("/jobs?doc_id=8&version=1").json() == {"job_id": 2}
            assert client.post("/jobs?version=0").status_code == 422
            assert recover(engine) == [2]
            assert recover(engine) == []
        with engine.connect() as db:
            assert list(db.scalars(text("SELECT id FROM receipts ORDER BY id"))) == [1, 2]
    finally:
        engine.dispose()


# region rollback
def test_rollback_then_resume(tmp_path):
    engine = create_engine(URL.create("sqlite", database=str(tmp_path / "rollback.db")))
    try:
        prepare(engine)
        with TestClient(build(engine), raise_server_exceptions=False) as client:
            assert client.post("/jobs").status_code == 202
            assert client.post("/jobs?version=2").status_code == 202
        with pytest.raises(RuntimeError, match="写回执后中断"):
            recover(engine, fail_after_receipt=True)
        with engine.connect() as db:
            assert db.scalar(text("SELECT count(*) FROM receipts")) == 0
            assert db.scalar(text("SELECT count(*) FROM jobs WHERE state='pending'")) == 2
        assert recover(engine) == [1, 2]
        assert recover(engine) == []
        with engine.connect() as db:
            assert list(db.scalars(text("SELECT id FROM receipts ORDER BY id"))) == [1, 2]
    finally:
        engine.dispose()
# endregion rollback
