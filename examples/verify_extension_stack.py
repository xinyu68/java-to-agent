"""选修。确认本机 Docker 已启动，再在 PyCharm 中运行此文件。"""

import shutil
import subprocess
from pathlib import Path
from uuid import uuid4


def main():
    docker = shutil.which("docker")
    if docker is None:
        raise SystemExit("工程版需要 Docker Compose。免容器实验请运行 verify_extension.py。")
    compose = Path(__file__).resolve().parent / "extension" / "compose.yaml"
    # 每次只清理本次创建的独立容器。数据使用 tmpfs，不挂载本机目录。
    command = [docker, "compose", "-p", "docs-" + uuid4().hex[:12], "-f", str(compose)]
    subprocess.run([*command, "config", "--quiet"], check=True)
    try:
        subprocess.run([*command, "up", "--build", "--exit-code-from", "check"], check=True)
    finally:
        subprocess.run([*command, "down", "--rmi", "local"], check=True)


if __name__ == "__main__":
    main()
