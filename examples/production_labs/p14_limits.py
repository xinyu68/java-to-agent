"""用可控时钟推演一条模型路由。单线程演示，不需要等待真实时间。"""
class Guard:
    def __init__(self):
        self.failures = 0
        self.blocked_until = 0
        self.used = 0
        self.second = None

    def request(self, now, call):
        if now < self.blocked_until:
            return "熔断中"
        if self.second != int(now):
            self.second = int(now)
            self.used = 0
        if self.used >= 2:
            return "本秒已满"
        self.used += 1
        code = call()
        if code == 503:
            self.failures += 1
            if self.failures >= 2:
                self.blocked_until = now + 5
        else:
            self.failures = 0
            self.blocked_until = 0
        return f"下游 {code}"


if __name__ == "__main__":
    guard = Guard()
    responses = iter([200, 200, 503, 503, 200])
    for t in [0.1, 0.2, 0.3, 1.0, 1.5, 2.0, 6.5]:
        print(t, guard.request(t, lambda: next(responses)))
