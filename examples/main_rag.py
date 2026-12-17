"""PyCharm 运行，默认使用 BM25。在运行配置设置 RAG_MODELS=1 启用本机模型。"""
import os

import uvicorn

from rag.neural import Models
from rag.service import build

if __name__ == "__main__":
    models = Models() if os.getenv("RAG_MODELS") == "1" else None
    uvicorn.run(build(models=models), host="127.0.0.1", port=8000)
