"""两个独立实验，共用业务身份定义，分别输出调度与策略回放。"""

import json

from production_labs.p25_platform import simulate
from production_labs.p27_release import NEW, OLD, replay, rollback


def run():
    shared = simulate(False)
    isolated = simulate(True)
    assert [r["jobs"]["O1"]["status"] for r in (shared, isolated)] == ["timeout", "done"]
    assert [r["jobs"]["B3"]["end"] for r in (shared, isolated)] == [12, 18]
    stable, gray = replay(OLD), replay(NEW)
    assert stable["passed"] == 4 and gray["passed"] == 3
    cutover = rollback()
    assert [row["policy"] for row in cutover] == ["gray", "stable"]
    return {"queue": {"shared": shared, "separate": isolated},
            "release": [stable, gray], "rollback": cutover}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, ensure_ascii=False))
