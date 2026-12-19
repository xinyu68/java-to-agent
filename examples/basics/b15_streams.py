"""对比读完、提前停止和主动关闭三种状态。"""

from inspect import getgeneratorstate


def stream():
    print("连接")
    try:
        for token in ["检", "索", "完成"]:
            print("读取", token)
            yield token
    finally:
        print("断开")


if __name__ == "__main__":
    parts = stream()
    print(getgeneratorstate(parts))
    for piece in parts:
        print("显示", piece)
        break
    print(getgeneratorstate(parts))
    parts.close()
    print(getgeneratorstate(parts))
    print(next(parts, "结束"))
