"""PyCharm 运行本机教学服务。默认协议回放，显式选择规格时才读本地权重。"""

import os

import uvicorn

from inference_lab.engine import load
from inference_lab.service import create_app

if __name__ == "__main__":
    engine = load(os.getenv("LAB_VARIANT", "replay"), os.getenv("LAB_MODEL_DIR"))
    uvicorn.run(create_app(engine), host="127.0.0.1", port=8040, ws="none")
