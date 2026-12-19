"""右键运行。只读合成题，逐次保留原始记录、错误题和对照表。"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
from tempfile import mkdtemp

from rag import core
from rag_eval import DAY, corpus, evaluate, pipeline, summarize


def save_rows(path, rows):
    with path.open("w", encoding="utf8") as out:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=out)


def write_report(root):
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="run-", dir=root))
    results = {}
    report = {"snapshot": str(DAY), "owner": "alice", "k": 3}
    report["source_sha256"] = {
        module.__name__: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
        for module in (core, corpus, pipeline)
    }
    for name, rewrite in [("bm25", False), ("expanded", True)]:
        rows = evaluate(rewrite=rewrite)
        results[name] = rows
        save_rows(folder / f"{name}.jsonl", rows)
        save_rows(folder / f"{name}-failed.jsonl", [r for r in rows if not r["passed"]])
        report[name] = {"all": summarize(rows)}
        for key in ("group", "split"):
            report[name][key] = {
                value: summarize([r for r in rows if r[key] == value])
                for value in sorted({r[key] for r in rows})
            }
    # region compare
    old = {r["id"]: r["passed"] for r in results["bm25"]}
    new = {r["id"]: r["passed"] for r in results["expanded"]}
    if old.keys() != new.keys():
        raise ValueError("题号不一致，不能对照")
    report["fixed"] = [k for k in old if not old[k] and new[k]]
    report["regressed"] = [k for k in old if old[k] and not new[k]]
    report["unresolved"] = [k for k in old if not old[k] and not new[k]]
    # endregion compare
    (folder / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    return folder, report


if __name__ == "__main__":
    output, scores = write_report(Path(__file__).resolve().parent / "data" / "rag-eval")
    for method in ("bm25", "expanded"):
        print(method, scores[method]["all"])
    for item in ("fixed", "regressed", "unresolved"):
        print(item, scores[item])
    print("原始记录与汇总", output)
    if os.getenv("RAGAS_IDS") == "1":
        from rag_eval.ragas_ids import check

        asyncio.run(check(output))
