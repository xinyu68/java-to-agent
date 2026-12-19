"""可选校对。独立的 Python 3.12 环境安装 ragas==0.4.4，关闭遥测。"""
import json
import os
from statistics import mean


# region measure
async def measure(rows):
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    from ragas.dataset_schema import SingleTurnSample
    from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall

    recall, precision = IDBasedContextRecall(), IDBasedContextPrecision()
    details = []
    for row in rows:
        if not row["gold"]:
            continue
        sample = SingleTurnSample(
            reference_context_ids=row["gold"], retrieved_context_ids=row["keys"]
        )
        r = await recall.single_turn_ascore(sample) if row["keys"] else 0.0
        p = await precision.single_turn_ascore(sample) if row["keys"] else 0.0
        if abs(r - row["recall"]) > 1e-8:
            raise ValueError(f"{row['id']} 的 ID 召回与手算不一致")
        details.append({"id": row["id"], "recall": r, "precision": p})
    return details
# endregion measure


async def check(folder):
    for name in ("bm25", "expanded"):
        source = folder / f"{name}.jsonl"
        rows = [json.loads(line) for line in source.read_text("utf8").splitlines()]
        details = await measure(rows)
        out = folder / f"{name}-ragas.json"
        out.write_text(json.dumps(details, indent=2), encoding="utf8")
        print(name, len(details), "ID 召回", round(mean(d["recall"] for d in details), 4),
              "ID 精度", round(mean(d["precision"] for d in details), 4))
