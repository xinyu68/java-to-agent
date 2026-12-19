"""三个文件构成完整的合成仓库。输入按创建时间和任务号降序排列。"""
import ast
from pathlib import Path

HISTORY = '''def list_tasks(rows, owner, limit):
    visible = [r for r in rows if r["owner"] == owner]
    return visible[:limit]
'''
FILES = {
    "history.py": HISTORY,
    "api.py": '''from history import list_tasks


def first_page(rows, user):
    return list_tasks(rows, user, 2)
''',
    "metrics.py": '''def count_tasks(rows):
    return len(rows)
''',
}


def checkout(root: Path):
    if root.is_symlink() or any(root.iterdir()):
        raise ValueError("只允许初始化新建的空练习目录")
    for name, source in FILES.items():
        with (root / name).open("x", encoding="utf-8") as handle:
            handle.write(source)


def locate(root: Path, symbol: str):
    """按定义和调用点查找，不把词频当成调用关系。只读固定的课堂文件。"""
    definitions, callers = [], []
    for name in FILES:
        source = (root / name).read_text("utf-8")
        if symbol not in source:
            continue
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == symbol:
                definitions.append((name, node.lineno, ast.get_source_segment(source, node)))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == symbol:
                    callers.append(f"{name}:{node.lineno}")
    if len(definitions) != 1:
        raise ValueError("需要唯一的函数定义")
    name, line, fragment = definitions[0]
    return {"file": name, "line": line, "definition": fragment, "callers": callers}
