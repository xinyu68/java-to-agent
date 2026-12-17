"""下载模型后运行，默认仅打印结果，不写入数据库。"""
import json

from rag.bench import report
from rag.neural import Models

if __name__ == "__main__":
    print(json.dumps(report(Models()), ensure_ascii=False, indent=2))
