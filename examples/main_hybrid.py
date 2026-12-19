"""PyCharm 运行本文件。默认数据库在本机临时目录，重启进程可接管过期任务。"""
import os
from pathlib import Path
from tempfile import gettempdir

import uvicorn

from hybrid.api import create_app
from hybrid.approval import HybridStore

if __name__ == "__main__":
    path = Path(gettempdir()) / "hybrid-classroom.sqlite3"
    store = HybridStore(os.getenv("HYBRID_DB", f"sqlite:///{path.as_posix()}"))
    store.setup()
    app = create_app(store, os.getenv("HYBRID_JAVA_URL", "http://127.0.0.1:8021"))
    uvicorn.run(app, host=os.getenv("HYBRID_HOST", "127.0.0.1"), port=8020)
