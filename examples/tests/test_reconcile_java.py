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
            link = url + "/business/REC-017?at=10:12"
            with httpx.Client(trust_env=False) as remote:
                assert remote.get(link).status_code == 403
                assert remote.get(link, headers={"X-Demo-Key": "demo-a"}).status_code == 409
            (tmp_path / "reconcile.csv").write_text("incomplete")
            assert run("10:12")["status"] == "unknown"
            child.terminate()
            child.wait(timeout=5)
            started = time.monotonic()
            assert run("10:12")["status"] == "unknown"
            assert time.monotonic() - started < 6
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=5)
        child.stdout.close()
