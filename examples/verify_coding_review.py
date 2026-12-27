"""在内存中对照两种固定的分页顺序。没有模型参与，不会读取或执行外部补丁。"""


# region review
def latest(rows, limit):
    # 这里的输入已按时间和编号倒序。
    return rows[:limit]


def wrong(rows, owner, limit):
    return [row for row in latest(rows, limit) if row["owner"] == owner]


def correct(rows, owner, limit):
    visible = [row for row in rows if row["owner"] == owner]
    return latest(visible, limit)


def review():
    rows = [{"id": "04", "owner": "bob"}, {"id": "03", "owner": "alice"}]
    expected = ["03"]
    findings = []
    for query in (wrong, correct):
        actual = [r["id"] for r in query(rows, "alice", 1)]
        print(query.__name__, "预期", expected, "实得", actual)
        if actual != expected:
            findings.append(query.__name__)
    return findings
# endregion review


if __name__ == "__main__":
    assert review() == ["wrong"]
