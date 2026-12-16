from concurrent.futures import ThreadPoolExecutor
from time import perf_counter, sleep


def read_meta(doc_id: int) -> str:
    sleep(0.03)
    return f"doc-{doc_id}"


if __name__ == "__main__":
    before = perf_counter()
    sequential = [read_meta(i) for i in range(4)]
    middle = perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        concurrent = list(pool.map(read_meta, range(4)))
    print(sequential == concurrent)
    print("顺序与并发耗时", middle - before, perf_counter() - middle)
