"""本机联调前启动 Java 与工作台。Compose 模式会额外验证 pgvector。"""

import os
import time

import httpx

from reconcile import rules


def verify():
    with httpx.Client(base_url="http://127.0.0.1:8022", timeout=20, trust_env=False) as client:
        config = client.get("/api/health").raise_for_status().json()
        assert config["business"] == "java"
        if os.getenv("RECON_MCP") == "1":
            assert config["mcp"]
        assert "Vue" in client.get("/static/vue.global.prod.js").raise_for_status().text
        for _ in range(10):
            result = client.post("/api/investigate", json={"order": "REC-017", "at": "10:12"})
            case = result.raise_for_status().json()
            if case["status"] == "matched":
                break
            time.sleep(1)
        assert case["evidence"] == ["TX-10086", "BZ-017"], case
        print("Java → 业务回执", case["evidence"], "trace", case["trace_id"])
        early = client.post("/api/investigate", json={"order": "REC-017"}).raise_for_status().json()
        assert early["status"] == "wait" and early["rule"] == "R02-v1", early
        issue = client.post("/api/investigate", json={"order": "REC-019"}).raise_for_status().json()
        assert issue["status"] == "duplicate"
        url = "/api/tasks/" + issue["task_id"]
        for _ in range(2):
            client.post(
                url + "/resume", json={"note": "两笔独立扣减，交人工核查"}
            ).raise_for_status()
        report = client.get(url + "/export").raise_for_status().json()
        assert report["state"] == "REVIEWED" and report["trace"].count("REVIEWED") == 1
        print("历史查询、重复扣减、复核与导出通过")
    if os.getenv("RECONCILE_PG_DSN"):
        rules.verify_pg()


if __name__ == "__main__":
    verify()
