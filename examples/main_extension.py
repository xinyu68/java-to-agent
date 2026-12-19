"""PyCharm 右键运行，打开 http://127.0.0.1:8023/docs 。关闭后丢弃临时库。"""

from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from extension.service import create_app

if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        app = create_app(Path(folder) / "documents.db")
        uvicorn.run(app, host="127.0.0.1", port=8023)
