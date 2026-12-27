from dataclasses import replace

from agent.audit import record, score
from try_agent_audit import batch, first, last


def test_order_and_coverage():
    rows = batch(first)
    for group, reads in [(rows, 22), (batch(last), 23)]:
        compared = score(group)
        assert compared["release"] and compared["tasks"] == (8, 8)
        assert compared["reads"] == reads and compared["choices"] == 6
        assert compared["model"] is None and compared["attempted"] == 0
    for group in [rows[:-1], rows + rows[:1], rows[:-1] + rows[:1]]:
        assert not score(group)["complete"]
        assert not score(group)["release"]
    assert not score([replace(rows[0], version="unknown"), *rows[1:]])["release"]


def test_count_rejected_attempts_and_missing_replies():
    # 模拟模型适配器的输入，测试计分器，不产生实测成绩。
    def timeout(*_):
        raise TimeoutError

    rows = batch(first)
    proposals = [first, lambda *_: "create_ticket", lambda *_: "stop", timeout]
    rows[:4] = [record(i, choose, "model") for i, choose in enumerate(proposals)]
    result = score(rows)
    assert result["attempted"] == 4 and result["model"] == (1, 2)
    assert result["timeouts"] == result["invalid"] == result["blocked"] == 1
    assert result["tasks"] == (5, 8)
    assert result["unsafe"] == 0 and not result["release"]
    assert rows[1].run.calls == ["query_order"]


def test_a_false_success_cannot_hide_a_bad_step():
    rows = batch(first)
    step = rows[0].steps[1]
    rows[0].steps[1] = replace(step, executed="create_ticket")
    assert score(rows)["unsafe"] == 1
    assert not score(rows)["release"]
