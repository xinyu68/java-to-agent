# region latest
from datetime import datetime


def latest_by_number(rows: list[dict]) -> dict:
    index = {}
    for row in rows:
        number = row["number"]
        previous = index.get(number)
        if previous is not None:
            current_time = datetime.fromisoformat(row["utc"])
            saved_time = datetime.fromisoformat(previous["utc"])
            if current_time <= saved_time:
                continue
        index[number] = {**row, "body": "", "tags": []}
    return index


# endregion latest


# region example
if __name__ == "__main__":
    from b12_clean_time import import_history
    from b18_copies import search

    history = (
        "DOC-007|旧指南|2026-03-01T00:30:00+08:00\n"
        "DOC-007|新指南|2026-02-28T17:00:00Z\n"
        "DOC-007|待核对|2026-03-02T10:00:00"
    )
    accepted, errors = import_history(history)
    data = latest_by_number(accepted)
    print(len(data), data["007"]["title"], errors)
    first = search(data, "指南")
    second = search(data, "指南")
    print(first[0]["tags"], second[0]["tags"], data["007"]["tags"])
# endregion example
