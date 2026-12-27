"""PyCharm 运行。教学故障与第十篇服务隔离，不需要启动 Java 或网络服务。"""
from contextlib import closing
from copy import deepcopy

from coding.receipts.contract import classroom, confirm
from coding.receipts.diagnosis import REVERSED, by_position, explain


# region mixed
def mixed(payload):
    bad = deepcopy(payload)
    a, b = bad["items"]
    a["ticket_id"], b["ticket_id"] = b["ticket_id"], a["ticket_id"]
    with closing(classroom()) as db:
        try:
            confirm(db, "alice", "J1", bad)
        except ValueError as error:
            assert str(error) == "票号归属未经核实"
        else:
            raise AssertionError("错配回执被接受")
        count, = db.execute("SELECT COUNT(*) FROM accepted").fetchone()
        assert count == 0
        print("只交换票号，确认记录数", count)
# endregion mixed


def verify(payload=REVERSED):
    wrong = by_position(["A17", "A18"], ["T-1002", "T-1001"])
    print("J1 按位置关联", wrong)
    expected = {"A17": "T-1001", "A18": "T-1002"}
    assert wrong != expected
    with closing(classroom()) as db:
        actual = confirm(db, "alice", "J1", payload)
        assert actual == expected
        print("J1 账本核对", actual)
        replay = {"version": 2, "items": payload["items"][::-1]}
        assert confirm(db, "alice", "J1", replay) == expected
        count, = db.execute("SELECT COUNT(*) FROM accepted").fetchone()
        assert count == 1
        print("重放后的确认记录数", count)
    mixed(payload)
    before, after = explain()
    assert before[1] == after[1] == sorted(expected.items())
    print("建索引前", before[0])
    print("建索引后", after[0])


if __name__ == "__main__":
    verify()
