"""检查随工程提供的 Compose 文件，不连接 Docker 引擎。"""
from pathlib import Path

import yaml


def check(config):
    services = config["services"]
    assert services["api"]["environment"]["LAB_ROLE"] == "api"
    assert services["worker"]["environment"]["LAB_ROLE"] == "worker"
    assert services["api"]["ports"] == ["127.0.0.1:8019:8019"]
    for name in ("db", "cache", "worker"):
        assert not services[name].get("ports")
    for name in ("api", "worker"):
        for dep, rule in services[name]["depends_on"].items():
            assert rule["condition"] == "service_healthy" and "healthcheck" in services[dep]
    return sorted(services)


if __name__ == "__main__":
    file = Path(__file__).resolve().parents[1] / "compose.yaml"
    config = yaml.safe_load(file.read_text(encoding="utf-8"))
    print("服务", check(config))
    print("只对本机开放 API")
    config["services"]["cache"]["ports"] = ["6379:6379"]
    try:
        check(config)
    except AssertionError:
        print("拒绝为 cache 增加宿主机端口")
