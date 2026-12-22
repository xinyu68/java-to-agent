def compare(exact, found, plan):
    overlap = set(exact).intersection(found)
    status = "顺序扫描，先核对 SQL 与数据" if "Seq Scan" in plan else "核对实际使用的索引"
    return f"{len(overlap)}/{len(exact)}", sorted(set(exact) - overlap), status


if __name__ == "__main__":
    exact = ["A1", "A3", "A5"]
    for approx in [["A1", "A5", "A7"], ["A3", "A1", "A5"]]:
        print(*compare(exact, approx, "")[:2])
    print(*compare(exact, ["A1", "A5"], "Seq Scan on handbook_parts"))
