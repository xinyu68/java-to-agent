"""在 PyCharm 直接运行。临时进程、合成身份和任务均仅用于本次验证。"""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

from a2a_lab.cluster import cluster
from a2a_lab.protocol import (
    DONE,
    STOP,
    WAIT,
    cancel,
    client,
    discover,
    headers,
    payload,
    read,
    send,
)
from a2a_lab.service import decide


def question(task):
    assert task["status"]["state"] == WAIT
    return task["status"]["message"]["parts"][0]["text"]


# region compete
def compete(lab, initial):
    ready = Barrier(2, timeout=10)

    def claim():
        with client() as http:
            ready.wait()
            return http.post(lab.trade + "/message:send", headers=headers(lab.alice),
                             json=payload("转交", initial))

    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(workers.map(lambda _: claim(), range(2)))
    winner, loser = sorted(responses, key=lambda r: r.status_code)
    assert winner.status_code == 200 and loser.status_code == 400
    assert loser.json()["error"]["message"] == "STALE_TURN"
    return winner.json()["task"]
# endregion compete


def count_tasks(lab):
    # 仅供验收独立查账。两个服务运行时各自只访问自己的数据库。
    with closing(sqlite3.connect(lab.folder / "policy.db")) as db:
        return db.execute("SELECT count(*) FROM jobs").fetchone()[0]


# region baseline
def compare(http, lab):
    labels = {"2026-05-31": "A2 转人工核查", "2026-06-01": "A2 等待约定日结束",
              "2026-06-02": "A2 等待约定日结束"}
    single = team = 0
    for day, expected in labels.items():
        single += int(decide(day) == expected)
        root = send(http, lab.trade, lab.alice, "P40")
        waiting = send(http, lab.trade, lab.alice, "转交", root)
        done = send(http, lab.trade, lab.alice, day, waiting)
        team += int(done["status"]["state"] == DONE
                    and done["artifacts"][0]["parts"][0]["text"] == expected)
    return single, team
# endregion baseline


def verify():
    with cluster() as lab, client() as http:
        assert discover(http, lab.trade, "trade") == lab.trade
        assert discover(http, lab.policy, "policy") == lab.policy
        print("发现 trade、policy")
        first = send(http, lab.trade, lab.alice, "P40")
        print(question(first))
        waiting = compete(lab, first)
        assert count_tasks(lab) == 1
        print("两次争抢，子任务", count_tasks(lab))
        print(question(waiting))
        complete = send(http, lab.trade, lab.alice, "2026-05-31", waiting)
        assert complete["status"]["state"] == DONE
        assert read(http, lab.trade, lab.alice, first["id"]) == complete
        answer = complete["artifacts"][0]["parts"][0]["text"]
        assert answer == "A2 转人工核查"
        print("交付", answer)
        other = send(http, lab.trade, lab.alice, "P40")
        pending = send(http, lab.trade, lab.alice, "转交", other)
        stopped = cancel(http, lab.trade, lab.alice, pending)
        assert stopped["status"]["state"] == STOP and "artifacts" not in stopped
        with closing(sqlite3.connect(lab.folder / "policy.db")) as db:
            phases = dict(db.execute("SELECT phase,count(*) FROM jobs GROUP BY phase"))
        assert phases == {"done": 1, "stopped": 1}
        print("取消 父子均已停止")
        one, both = compare(http, lab)
        assert one == both == 3
        print(f"单角色 {one}/3，跨服务 {both}/3")


if __name__ == "__main__":
    verify()
