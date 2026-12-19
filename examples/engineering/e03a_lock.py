"""只读对照本项目声明、锁文件与已安装发行包。"""

import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def inspect(root: Path, name: str) -> tuple[str, list[str], str]:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    locked = sorted({p["version"] for p in lock["package"] if p["name"] == name})
    try:
        current = version(name)
    except PackageNotFoundError:
        current = "缺失"
    return project["requires-python"], locked, current


if __name__ == "__main__":
    base = Path(__file__).resolve().parents[1]
    for name in ("pydantic", "httpx"):
        print(name, *inspect(base, name))
