from agent.bench import compare, grade

rows = list(compare())
for case, runs in rows:
    print(case[1], case[2], case[3], [len(run.calls) for run in runs])
for i, version in enumerate(("固定流程", "脚本选路", "LangGraph 脚本选路")):
    passed = sum(grade(runs[i], case) for case, runs in rows)
    calls = sum(len(runs[i].calls) for case, runs in rows)
    print(version, f"{passed}/{len(rows)}", "读取", calls)
