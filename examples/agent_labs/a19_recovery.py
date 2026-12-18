"""父进程只负责传递临时库路径。两个子进程不共享内存。"""
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from agent.flow import build, config, initial


def worker(path, stage):
    with SqliteSaver.from_conn_string(path) as saver:
        app = build(saver, path)
        cfg = config("t1")
        if stage == "start":
            result = app.invoke(initial("t1", "alice", "A17", 20), cfg)
        else:
            assert app.get_state(cfg).interrupts
            result = app.invoke(Command(resume="approve"), cfg)
        print(stage, result["status"])


if __name__ == "__main__":
    if len(sys.argv) == 3:
        worker(*sys.argv[1:])
    else:
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / "case.db")
            root = Path(__file__).resolve().parents[1]
            for stage in ("start", "resume"):
                cmd = [sys.executable, "-m", "agent_labs.a19_recovery", path, stage]
                process = subprocess.run(cmd, cwd=root, check=True, capture_output=True, text=True)
                print(process.stdout.strip())
