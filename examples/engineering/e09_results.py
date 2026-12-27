from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor


def checksum(n):
    return sum(i * i % 97 for i in range(n))


if __name__ == "__main__":
    jobs = [3, 1, 4]
    expected = [checksum(n) for n in jobs]
    print("串行", expected)

    with ThreadPoolExecutor(max_workers=2) as pool:
        threaded = list(pool.map(checksum, jobs))
    print("线程", threaded)

    with ProcessPoolExecutor(max_workers=2) as pool:
        processed = list(pool.map(checksum, jobs))
    print("进程", processed)
