"""直接在 PyCharm 中运行。只读临时合成库，不需要 API Key。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from data_agent.fixture import seed
from data_agent.flow import CONFIRMED, QUESTION, analyze, ask
from data_agent.metrics import compare, describe
from data_agent.query import proposal, read

# region labels
EXPECTED = {
    "2026-01": [("东", 3, 1), ("西", 1, 0)],
    "2026-02": [("东", 2, 1), ("西", 2, 1)],
    "2026-03": [],
}
# endregion labels


def run(folder):
    db = seed(folder)
    print(QUESTION, "→", ask(db, QUESTION)["message"])
    confirmed = ask(db, CONFIRMED)
    print(confirmed["trace"], confirmed["message"])
    by_month = {}
    for month, expected in EXPECTED.items():
        query = proposal(month)
        rows = read(db, query)
        assert rows == read(db, query, reference=True) == expected
        by_month[month] = rows
        print(month, rows, describe(rows))
    print(compare(by_month["2026-01"], by_month["2026-02"]))
    for candidate, options in [
        (proposal() | {"tenant": "B"}, {}),
        (proposal(), {"limit": 1}),
        (proposal(), {"timeout_ms": 0}),
        (proposal(), {"stale": True}),
    ]:
        result = analyze(db, candidate, **options)
        print(result["trace"], result["message"])


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        run(Path(tmp))
