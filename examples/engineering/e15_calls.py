"""测量同样的成功和失败数量下，标题解析执行了多少次。"""

import cProfile
import pstats


def parse(text):
    first, _, body = text.partition("\n")
    title = first.removeprefix("# ").strip()
    if not first.startswith("# ") or not title:
        raise ValueError("首行需要一级标题")
    return title, body.strip()


def count_results(samples):
    valid = 0
    failed = 0
    for raw in samples:
        try:
            parse(raw.decode("utf-8-sig"))
        except ValueError:
            failed += 1
        else:
            valid += 1
    return valid, failed


def measure(samples):
    profiler = cProfile.Profile()
    valid, failed = profiler.runcall(count_results, samples)
    stats = pstats.Stats(profiler).get_stats_profile()
    calls = stats.func_profiles["parse"].ncalls
    print("成功", valid, "失败", failed, "解析次数", calls)


if __name__ == "__main__":
    documents = []
    for index in range(60):
        if index % 10 == 0:
            documents.append(b"body")
        else:
            documents.append(b"# API")
    measure(documents)
    documents[0] = b"\xff"
    measure(documents)
