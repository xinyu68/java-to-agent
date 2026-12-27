"""可选 pandas 对照。在 PyCharm 的解释器中安装 pandas 后运行。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from data_agent.fixture import seed
from data_agent.query import proposal, read


def summarize(db):
    import pandas as pd

    # region frame
    records = []
    for month in ("2026-01", "2026-02"):
        for area, paid, done in read(db, proposal(month)):
            records.append({"month": month, "area": area, "paid": paid, "done": done})
    frame = pd.DataFrame.from_records(records)
    grouped = frame.groupby("month", as_index=False)[["paid", "done"]].sum()
    grouped["share"] = grouped["done"] / grouped["paid"].where(grouped["paid"] > 0)
    return grouped.to_dict("records")
    # endregion frame


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        print(summarize(seed(Path(tmp))))
