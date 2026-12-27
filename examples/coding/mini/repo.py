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
    definitions, callers, sources = [], [], {}
    for name in FILES:
        source = (root / name).read_text("utf-8")
        sources[name] = source
        if symbol not in source:
            continue
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == symbol:
                definitions.append((name, node.lineno, ast.get_source_segment(source, node)))
    if len(definitions) != 1:
        raise ValueError("需要唯一的函数定义")
    name, line, fragment = definitions[0]
    for file, source in sources.items():
        for lineno in calls_in(source, Path(name).stem, symbol, local=file == name):
            callers.append(f"{file}:{lineno}")
    return {"file": name, "line": line, "definition": fragment, "callers": callers}


# region bindings
def calls_in(source, module, symbol, *, local=False):
    """只确认直线代码里的显式导入、调用和简单赋值。分支和动态绑定不作推断。"""
    lines = []

    def visit(statements, bound):
        for node in statements:
            if isinstance(node, ast.ImportFrom):
                for spec in node.names:
                    name = spec.asname or spec.name
                    bound.discard(name)
                    if not node.level and node.module == module and spec.name == symbol:
                        bound.add(name)
            elif isinstance(node, ast.FunctionDef):
                bound.discard(node.name)
                if local and node.name == symbol:
                    bound.add(symbol)
                args = {p.arg for p in ast.walk(node.args) if isinstance(p, ast.arg)}
                assigned = {p.id for p in ast.walk(node) if isinstance(p, ast.Name)
                            and isinstance(p.ctx, ast.Store)}
                visit(node.body, bound - args - assigned)
            elif isinstance(node, (ast.Assign, ast.Expr, ast.Return)):
                call = node.value
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id in bound:
                    lines.append(call.lineno)
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        for name in ast.walk(target):
                            if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store):
                                bound.discard(name.id)
            else:
                bound.clear()

    visit(ast.parse(source).body, set())
    return sorted(lines)
# endregion bindings
