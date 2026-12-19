"""PyCharm 直接运行。真实执行图和进程内 MCP 调用，用离线策略代替模型。"""
import asyncio

from fastapi.testclient import TestClient

from multi_case.api import app
from multi_case.bench import DEV, HOLDOUT, compare


async def main():
    for name, cases in [("开发", DEV), ("预留", HOLDOUT)]:
        for mode, stat in (await compare(cases)).items():
            n = len(cases)
            print(name, mode, f"通过 {stat['passed']}/{n}", f"证据 {stat['supported']}/{n}",
                  "读取", stat["calls"], "平均毫秒", round(stat["ms"] / n, 2))
            assert stat["passed"] == n


if __name__ == "__main__":
    with TestClient(app) as client:
        body = {"orders": ["A17", "T30", "P40", "A17"], "minute": 20}
        response = client.post("/investigations", json=body)
        response.raise_for_status()
        for item in response.json():
            print(item["order"], item["status"], item["advice"])
    asyncio.run(main())
