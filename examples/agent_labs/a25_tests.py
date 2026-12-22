"""用真实图检验工具调用边界，替换提议、读取和写入。"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from langgraph.checkpoint.memory import InMemorySaver

from agent.flow import build, config, initial


def count_calls(proposals):
    choose = Mock(side_effect=proposals)
    observer = Mock(return_value={"facts": {"query_order": "普通"}})
    writer = Mock()
    with TemporaryDirectory() as folder:
        app = build(InMemorySaver(), Path(folder) / "cases.db", choose, writer, observer=observer)
        result = app.invoke(initial("t1", "alice", "A17", 20), config("t1"))
    assert result["status"] == "blocked"
    assert choose.call_args_list[0].args == (["query_order"], {})
    writer.assert_not_called()
    if observer.called:
        assert observer.call_args.args[0]["action"] == "query_order"
        assert result["facts"] == {"query_order": "普通"}
    else:
        assert result["facts"] == {}
    return choose.call_count, observer.call_count, writer.call_count


def test_illegal_action():
    assert count_calls(["create_ticket"]) == (1, 0, 0)


def test_repeated_read():
    assert count_calls(["query_order", "query_order"]) == (2, 1, 0)


if __name__ == "__main__":
    test_illegal_action()
    test_repeated_read()
    print("选择 读取 写入")
    print("首轮非法", count_calls(["create_ticket"]))
    print("重复读取", count_calls(["query_order", "query_order"]))
