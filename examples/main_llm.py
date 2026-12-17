"""在 PyCharm 运行这个文件，再打开本机 8000 端口的 /docs。"""
import uvicorn

from qa.service import build

app = build()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
