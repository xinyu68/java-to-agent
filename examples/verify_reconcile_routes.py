"""在 PyCharm 直接运行，输出路径题完整报告，不使用真实账单和模型。"""

import json

from reconcile.scenarios import run

if __name__ == "__main__":
    print(json.dumps(run("dev") + run("holdout"), ensure_ascii=False, indent=2))
