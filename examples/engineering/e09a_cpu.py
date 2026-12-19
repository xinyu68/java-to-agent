"""只比较结果是否相等。计时包含建池与传送结果。"""

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from time import perf_counter


def checksum(n: int) -> int:
    return sum(i * i % 97 for i in range(n))


if __name__ == "__main__":
    jobs = [150_000, 250_000, 150_000, 250_000]
    start = perf_counter()
    expected = list(map(checksum, jobs))
    print("串行", expected, round(perf_counter() - start, 4))
    for pool_type in (ThreadPoolExecutor, ProcessPoolExecutor):
        start = perf_counter()
        with pool_type(max_workers=2) as pool:
            actual = list(pool.map(checksum, jobs))
        print(pool_type.__name__, actual == expected, round(perf_counter() - start, 4))
