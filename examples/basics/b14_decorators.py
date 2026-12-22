from functools import wraps
from time import perf_counter


def timed(label):
    def decorate(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            start = perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                elapsed = (perf_counter() - start) * 1000
                print(f"{label} · {func.__name__} 耗时 {elapsed:.3f} ms")
        return wrapped
    return decorate


@timed("检索")
def find(keyword: str) -> list[str]:
    return [t for t in ["接口规范", "接口测试", "部署"] if keyword in t]


if __name__ == "__main__":
    print(find(keyword="接口"))
