from tempfile import TemporaryDirectory
from unittest.mock import Mock

from langgraph.checkpoint.memory import InMemorySaver

from agent.flow import build, config, initial


def test_illegal_action():
    choose = Mock(return_value="create_ticket")
    write = Mock()
    with TemporaryDirectory() as folder:
        app = build(InMemorySaver(), folder, choose, write)
        result = app.invoke(initial("t1", "alice", "A17", 20), config("t1"))
    choose.assert_called_once_with(["query_order"], {})
    write.assert_not_called()
    assert result["status"] == "blocked"
    assert result["facts"] == {}


if __name__ == "__main__":
    test_illegal_action()
    print("非法提议被拦截，工具和写入都未发生")
