"""教学请求样本。延迟取最近秩分位数，错误不混入成功样本。"""
import json
import math


def report(rows):
    good = [r for r in rows if r["ok"]]
    completed = sorted(r["ms"] for r in good)
    first = [r["first"] for r in good if r["first"] is not None]
    return {
        "requests": len(rows),
        "success": round(len(good) / len(rows), 3) if rows else None,
        "p95_ms": completed[math.ceil(len(good) * 0.95) - 1] if good else None,
        "mean_first_ms": sum(first) / len(first) if first else None,
        "first_samples": len(first),
    }


if __name__ == "__main__":
    rows = [{"ok": True, "ms": n * 100, "first": n * 10} for n in range(1, 21)]
    rows.append({"ok": False, "ms": 5000, "first": None})
    print(json.dumps(report(rows)))
    print(json.dumps(report([])))
    print(json.dumps(report([{"ok": True, "ms": 100, "first": None},
                             {"ok": False, "ms": 300, "first": 40}])))
