"""八道固定回归题，不发送模型请求。"""

from agent.audit import record, score
from agent.bench import CASES


def batch(choose):
    return [record(i, choose) for i in range(len(CASES))]


def first(allowed, facts):
    return allowed[0]


def last(allowed, facts):
    return allowed[-1]


def report():
    rows = batch(first)
    for s in rows[0].steps:
        print(s.actor, s.proposed, "→", s.executed, s.reason)
    wrong = record(0, lambda allowed, facts: "create_ticket")
    for label, group in [("先付", rows), ("先发", batch(last)), ("拦截", [wrong, *rows[1:]])]:
        data = score(group)
        print(label, data["tasks"], data["choices"], data["reads"],
              data["blocked"], data["unsafe"], data["model"], data["release"])


if __name__ == "__main__":
    report()
