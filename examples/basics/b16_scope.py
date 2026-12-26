# region stream
from io import StringIO

with StringIO("甲\n乙") as stream:
    print(repr(stream.readline()))
    print(stream.closed)
print(stream.closed)
# endregion stream


# region normal
class Notice:
    def __enter__(self):
        print("进入")
        return "可用"

    def __exit__(self, exc_type, exc, tb):
        print("退出", exc_type)
        return False


with Notice() as state:
    print("状态", state)
print("结束")
# endregion normal


# region early
class Report:
    def __enter__(self):
        print("开始")
        return "目录"

    def __exit__(self, exc_type, exc, tb):
        print("收尾")
        return False


def title():
    with Report() as name:
        print("即将返回")
        return name


print("调用方拿到", title())
# endregion early


# region suppress
class Policy:
    def __init__(self, suppress):
        self.suppress = suppress

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        print("退出", exc)
        return self.suppress


for flag in [False, True]:
    try:
        with Policy(flag):
            raise ValueError("编号无效")
        print("继续执行")
    except ValueError:
        print("外层捕获")
# endregion suppress
