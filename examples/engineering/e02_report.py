import sys
from importlib.metadata import PackageNotFoundError, version
from importlib.util import find_spec
from pathlib import Path

print("Python", sys.version_info[:2])
print("虚拟环境", sys.prefix != sys.base_prefix)

names = [
    "pydantic",
    "pydantic-settings",
    "fastapi",
    "httpx",
    "pytest",
    "python-multipart",
    "definitely-missing-demo",
]
for name in names:
    try:
        print(name, version(name))
    except PackageNotFoundError:
        print(name, "未安装")

spec = find_spec("httpx")
if spec is not None and spec.origin:
    path = Path(spec.origin)
    print("导入位置", path.parent.name, path.name)
