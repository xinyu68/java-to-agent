from datetime import datetime


def choose_latest(rows):
    latest = {}
    for number, title, time in rows:
        moment = datetime.fromisoformat(time)
        previous = latest.get(number)
        if previous is not None:
            if moment <= previous["moment"]:
                continue
        latest[number] = {
            "title": title,
            "moment": moment,
        }
    return latest


rows = [
    ("007", "旧指南", "2026-02-28T16:30:00Z"),
    ("010", "新版", "2026-03-01T01:00:00Z"),
    ("007", "修订版", "2026-02-28T17:00:00Z"),
    ("007", "同一时刻", "2026-03-01T01:00:00+08:00"),
]
selected = choose_latest(rows)
print(len(selected))
print(selected["007"]["title"])
