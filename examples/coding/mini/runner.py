"""唯一可执行的操作是对内置样本运行固定验收脚本。模型不能提供路径、命令或源代码。"""
import difflib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .repo import FILES, HISTORY


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    placement: Literal["after_limit", "before_limit"]


def render(edit: Edit) -> str:
    source = HISTORY.replace("owner, limit):", "owner, limit, status=None):")
    predicate = 'status is None or r["status"] == status'
    if edit.placement == "after_limit":
        line = f"return [r for r in visible[:limit] if {predicate}]"
    else:
        line = f"matched = [r for r in visible if {predicate}]\n    return matched[:limit]"
    return source.replace("return visible[:limit]", line)


def patch(root: Path, edit: Edit):
    target = root / "history.py"
    if root.is_symlink() or target.is_symlink() or target.read_text("utf-8") != HISTORY:
        raise ValueError("练习基线已变化")
    updated = render(edit)
    target.write_text(updated, encoding="utf-8")
    return "".join(difflib.unified_diff(
        HISTORY.splitlines(True), updated.splitlines(True), "a/history.py", "b/history.py"
    ))


# 用可读的固定预期值验收。旧调用和新接口分别验证。
CHECK = """import json
import runpy

list_tasks = runpy.run_path("history.py")["list_tasks"]
rows = [
    {"id": "04", "owner": "bob",   "status": "DONE"},
    {"id": "03", "owner": "alice", "status": "OPEN"},
    {"id": "02", "owner": "alice", "status": "DONE"},
    {"id": "01", "owner": "alice", "status": "DONE"},
]
cases = [
    ("old_call", ("alice", 2), ["03", "02"]),
    ("fill_page", ("alice", 2, "DONE"), ["02", "01"]),
    ("limit_one", ("alice", 1, "DONE"), ["02"]),
    ("owner", ("bob", 2, "DONE"), ["04"]),
    ("empty", ("bob", 2, "OPEN"), []),
]
failures = []
for name, args, expected in cases:
    try:
        actual = [r["id"] for r in list_tasks(rows, *args)]
    except TypeError:
        actual = "signature_error"
    if actual != expected:
        failures.append({"test": name, "actual": actual, "expected": expected})
print(json.dumps(failures))
"""


def check(root: Path):
    # 只测试固定基线或由封闭的模板生成的两个候选，拒绝执行任意替换文本。
    allowed = {HISTORY, render(Edit(placement="before_limit")), render(Edit(placement="after_limit"))}
    for name, original in FILES.items():
        path = root / name
        if path.is_symlink() or path.read_text("utf-8") not in (
            allowed if name == "history.py" else {original}
        ):
            raise ValueError("超出课堂代码范围")
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", CHECK], cwd=root, env=env,
        timeout=5, check=True, capture_output=True, text=True, encoding="utf-8",
    )
    return json.loads(result.stdout)
