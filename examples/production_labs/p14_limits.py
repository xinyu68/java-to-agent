"""单进程限流和半开探测。用可控时间和两个真实线程复现重叠请求。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock


# region guard
class Guard:
    def __init__(self):
        self.lock = Lock()
        self.failures = self.used = self.generation = 0
        self.blocked_until = self.second = None
        self.testing = False

    def request(self, now, call):
        with self.lock:
            if self.blocked_until is not None and now < self.blocked_until:
                return "熔断中"
            if self.testing:
                return "探测中"
            if self.second != int(now):
                self.second, self.used = int(now), 0
            if self.used >= 2:
                return "本秒已满"
            self.used += 1
            self.testing = self.blocked_until is not None
            generation = self.generation

        # 网络等待放在锁外，另一请求才能立刻读到“探测中”。
        try:
            code = call()
        except Exception:
            self.record(generation, now, failed=True)
            raise
        self.record(generation, now, failed=code == 503)
        return f"下游 {code}"

    def record(self, generation, now, failed):
        with self.lock:
            if generation != self.generation:
                return  # 上一轮请求的迟到响应不能解除新的熔断
            self.testing = False
            if not failed:
                self.failures = 0
                self.blocked_until = None
                return
            self.failures += 1
            if self.failures >= 2:
                self.blocked_until = now + 5
                self.generation += 1
# endregion guard


# region race
def compete():
    guard = Guard()
    for t in (1, 1.5):
        guard.request(t, lambda: 503)
    entered, release = Event(), Event()
    hits = []

    def slow():
        hits.append("probe")
        entered.set()
        if not release.wait(5):
            raise TimeoutError("未收到放行信号")
        return 503

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(guard.request, 6.5, slow)
        try:
            if not entered.wait(5):
                raise TimeoutError("第一次探测未发出")
            second = pool.submit(guard.request, 6.5, slow).result(timeout=3)
        finally:
            release.set()
        return first.result(), second, len(hits), guard.request(7, lambda: 200)
# endregion race


def attempts(limits):
    calls = 0

    def send(depth):
        nonlocal calls
        if depth == len(limits):
            calls += 1
            return False  # 下游持续失败，本对照不接熔断器
        return any(send(depth + 1) for _ in range(limits[depth]))

    send(0)
    return calls


if __name__ == "__main__":
    guard = Guard()
    responses = iter([200, 200, 503, 503, 200])
    for t in [0.1, 0.2, 0.3, 1.0, 1.5, 2.0, 6.5]:
        print(t, guard.request(t, lambda: next(responses)))
    print("并发探测", *compete())
    print("下游调用", attempts([3, 3, 3]), attempts([1, 1, 3]))
