"""用临时目录和空闲端口调用真实 Java。只在有 JDK 的环境运行。"""

import os
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from reconcile.app import create_app


# region dated
def check_dates(remote, url, snapshot):
    version = "v2:batch01"
    link = url + "/v2/business/REC-017"
    headers = {"X-Demo-Key": "demo-a", "X-Snapshot": version}
    first = "2026-03-01T23:59:00Z"
    before = "2026-03-02T00:01:00Z"
    second = "2026-03-02T00:02:00Z"

    def query(at):
        return remote.get(link, params={"at": at}, headers=headers)

    snapshot.write_text(
        version + "\norder_id,side,tx_id,cents,occurred,visible\n"
        f"REC-017,business,A,10000,{first},{first}\n"
        f"REC-017,business,B,10000,{first},{second}\n", encoding="utf-8",
    )
    assert "business,A" in query(before).raise_for_status().text
    assert "business,B" not in query(before).text
    assert len(query(second).raise_for_status().text.splitlines()) == 3
    assert query("00:01").status_code == 400
    assert query("2026-02-30T00:01:00Z").status_code == 400
    assert remote.get(url + "/business/REC-017?at=00:01", headers=headers).status_code == 409
    snapshot.write_text(snapshot.read_text().replace(second, "00:02"), encoding="utf-8")
    assert query(before).status_code == 503


# endregion dated


@pytest.mark.skipif(not shutil.which("javac"), reason="需要 JDK，完整联调另见 Compose")
@pytest.mark.parametrize("mcp", [False, True])
def test_java_snapshot(tmp_path, mcp):
    source = (
        Path(__file__).resolve().parents[1] / "reconcile/java/src/main/java/lab/LedgerService.java"
    )
    subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(tmp_path), source], check=True, timeout=30
    )
    config = {
        **os.environ,
        "RECON_SNAPSHOT": str(tmp_path / "reconcile.csv"),
        "RECON_JAVA_PORT": "0",
        "RECON_HOST": "127.0.0.1",
    }
    child = subprocess.Popen(
        ["java", "-cp", str(tmp_path), "lab.LedgerService"],
        stdout=subprocess.PIPE,
        text=True,
        env=config,
    )
    try:
        port = int(child.stdout.readline().strip().split(":")[-1])
        url = f"http://127.0.0.1:{port}"
        with TestClient(
            create_app(tmp_path / "cases.sqlite3", java_url=url, use_mcp=mcp)
        ) as client:

            def run(at):
                reply = client.post("/api/investigate", json={"order": "REC-017", "at": at})
                return reply.raise_for_status().json()

            assert run("10:05")["status"] == "wait"
            later = run("10:12")
            assert later["status"] == "matched"
            expected = ["mcp:business", "java:http_200", "mcp:ok"] if mcp else ["java:http_200"]
            assert later["diagnostics"] == expected
            assert client.get("/api/tasks/" + later["task_id"] + "/export").json() == later
            link = url + "/business/REC-017?at=10:12"
            snapshot = tmp_path / "reconcile.csv"
            original = snapshot.read_text("utf-8")
            with httpx.Client(trust_env=False) as remote:
                assert remote.get(link).status_code == 403
                assert remote.get(link, headers={"X-Demo-Key": "demo-a"}).status_code == 409
                headers = {"X-Demo-Key": "demo-a", "X-Snapshot": original.splitlines()[0]}
                dated = url + "/v2/business/REC-017?at=2026-03-02T00:01:00Z"
                assert remote.get(dated, headers=headers).status_code == 409
                check_dates(remote, url, snapshot)
            stale = run("10:12")
            assert stale["status"] == "unknown" and "java:http_409" in stale["diagnostics"]
            snapshot.write_text(original, encoding="utf-8")
            issue = client.post("/api/investigate", json={"order": "REC-018"}).json()
            path = "/api/tasks/" + issue["task_id"]
            saved = client.post(path + "/resume", json={"note": "保留原记录"}).json()
            assert saved["state"] == "REVIEWED"
            child.terminate()
            child.wait(timeout=5)
            started = time.monotonic()
            down = run("10:20")
            assert down["status"] == "unknown" and down["facts"]["diff_cents"] is None
            assert down["evidence"] == ["TX-10086"] and down["state"] == "WAITING_REVIEW"
            assert time.monotonic() - started < 6
            child.stdout.close()
            child = subprocess.Popen(
                ["java", "-cp", str(tmp_path), "lab.LedgerService"],
                stdout=subprocess.PIPE, text=True, env={**config, "RECON_JAVA_PORT": str(port)},
            )
            assert child.stdout.readline().strip().endswith(f":{port}")
            restored = run("10:20")
            assert restored["status"] == "matched"
            assert restored["evidence"] == ["TX-10086", "BZ-017"]
            assert client.get(path + "/export").json() == saved
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=5)
        child.stdout.close()
