import sys
from importlib.metadata import PackageNotFoundError, version

print(sys.executable)
for name in ("pydantic", "pydantic-settings", "fastapi", "httpx", "pytest"):
    try:
        print(name, version(name))
    except PackageNotFoundError:
        print(name, "当前解释器中未安装")
