"""PyCharm 运行。只为分页练习启动 API，不领取任务，不调用模型。"""
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from coding.history.api import history_app
from coding.history.fixtures import example_store

if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        store = example_store(Path(folder) / "history.sqlite3")
        try:
            uvicorn.run(history_app(store), host="127.0.0.1", port=8030)
        finally:
            store.engine.dispose()
