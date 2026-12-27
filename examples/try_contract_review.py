"""位置参数的沉默错绑与任务续跑。只操作临时目录中的三份固定教学文件。"""
from inspect import signature
from pathlib import Path
from tempfile import TemporaryDirectory

from coding.mini.repo import FILES, HISTORY, checkout
from coding.mini.runner import Edit, check, patch


# region calls
def broken(rows, owner, status=None, limit=20):
    visible = [r for r in rows if r["owner"] == owner]
    return [r for r in visible if status is None or r["status"] == status][:limit]


def compatible(rows, owner, limit, status=None):
    visible = [r for r in rows if r["owner"] == owner]
    return [r for r in visible if status is None or r["status"] == status][:limit]


def compare(function):
    rows = [
        {"id": "03", "owner": "alice", "status": "OPEN"},
        {"id": "02", "owner": "alice", "status": "DONE"},
        {"id": "01", "owner": "alice", "status": "DONE"},
    ]
    binding = signature(function).bind(rows, "alice", 2)
    positional = function(rows, "alice", 2)
    named = function(rows, "alice", limit=2)
    return (binding.arguments.get("limit"), binding.arguments.get("status"),
            [r["id"] for r in positional], [r["id"] for r in named])
# endregion calls


# region resume
def resume(root, saved):
    if root.is_symlink() or set(saved) != set(FILES):
        return "需要检查范围"
    for name in FILES:
        path = root / name
        if (path.is_symlink() or not path.is_file() or saved[name] != FILES[name]
                or path.read_text("utf-8") != saved[name]):
            return "基线已变化 " + name
    failures = check(root)
    if not failures:
        return "没有复现"
    patch(root, Edit(placement="before_limit"))
    return "仍有失败" if check(root) else "等待审查"
# endregion resume


def demo():
    for method in (broken, compatible):
        print(method.__name__, *compare(method))
    for changed in (True, False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkout(root)
            initial = {name: (root / name).read_text("utf-8") for name in FILES}
            print("中断前失败", len(check(root)))
            if changed:
                other = initial["api.py"] + "\n# 新的调用点待确认\n"
                (root / "api.py").write_text(other, encoding="utf-8")
            print(resume(root, initial))
            if changed:
                assert (root / "api.py").read_text("utf-8") == other
                assert (root / "history.py").read_text("utf-8") == HISTORY


if __name__ == "__main__":
    demo()
