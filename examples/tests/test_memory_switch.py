import pytest
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.memory import InMemoryStore

from agent.flow import bind_target, build, config, initial
from try_agent_memory import remember
from try_memory_view import Hint, messages
from try_order_switch import entries, replay, respond, switch, write_active


def test_forget_with_old_retrieval_and_new_conversation():
    store = InMemoryStore()
    a, b = ("a", "user"), ("b", "user")
    remember(store, a, 3, "英文", confirmed=True)
    remember(store, b, 3, "中文", confirmed=True)
    stale = [Hint(a, 3, "英文"), Hint(a, 3, "英文"), Hint(b, 3, "中文")]
    assert len(messages(store, a, "进度", stale)) == 2
    assert remember(store, a, 4, None, confirmed=True) == "forgotten"
    assert remember(store, a, 3, "英文", confirmed=True) == "stale"
    assert messages(store, a, "新话题", stale) == [{"role": "user", "content": "新话题"}]
    assert messages(store, b, "新话题", stale)[0]["content"] == "回复语言为中文"
    remember(store, a, 5, "中文", confirmed=True)
    assert len(messages(store, a, "新话题", stale)) == 1


def test_stale_approval_after_process_restart(capsys):
    assert replay() == [("session7-v2", "A18")]
    assert capsys.readouterr().out.splitlines() == [
        "session7-v1 A17 review", "session7-v2 A18 review", "expired []",
        "ticketed [('session7-v2', 'A18')]", "ticketed [('session7-v2', 'A18')]",
    ]


def test_changed_between_resume_and_commit(tmp_path):
    path = str(tmp_path / "task.db")
    task = switch(path, 1, "A17")
    bind_target(path, task, "A17")
    switch(path, 2, "A18")
    with pytest.raises(ValueError, match="目标已变"):
        write_active(path, task)
    with pytest.raises(ValueError):
        switch(path, 2, "A17")
    with pytest.raises(PermissionError):
        switch(path, 3, "B01")
    assert entries(path) == []


def test_reject(tmp_path):
    path = str(tmp_path / "task.db")
    task = switch(path, 1, "A17")
    with SqliteSaver.from_conn_string(path) as saver:
        graph = build(saver, path, writer=write_active)
        graph.invoke(initial(task, "alice", "A17", 20), config(task))
        assert respond(graph, path, task, "reject") == "rejected"
        assert respond(graph, path, task, "approve") == "rejected"
        assert entries(path) == []
