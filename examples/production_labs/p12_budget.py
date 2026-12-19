"""一个租户、一个预算周期。用整数毫点计费，避免小数累计误差。"""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock


def charge(inputs, outputs):
    if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
        raise ValueError("用量必须是非负整数")
    return inputs + 4 * outputs


class Wallet:
    def __init__(self, limit):
        self.free = limit
        self.pending = {}
        self.spent = {}
        self.lock = Lock()

    def reserve(self, key, amount):
        if type(amount) is not int or amount <= 0:
            raise ValueError("预留金额无效")
        with self.lock:
            if key in self.pending or key in self.spent or amount > self.free:
                return False
            self.free -= amount
            self.pending[key] = amount
            return True

    def settle(self, key, actual):
        if type(actual) is not int or actual < 0:
            raise ValueError("结算金额无效")
        with self.lock:
            if key in self.spent:
                if self.spent[key] != actual:
                    raise ValueError("结算金额冲突")
                return False
            held = self.pending.pop(key)
            self.free += held - actual
            self.spent[key] = actual
            return True


if __name__ == "__main__":
    account = Wallet(4000)
    bound = charge(800, 400)
    with ThreadPoolExecutor(max_workers=2) as pool:
        ok = list(pool.map(lambda k: account.reserve(k, bound), ("a", "b")))
    print("成功预留", sum(ok), "可用毫点", account.free)
    winner = next(iter(account.pending))
    print("首次结算", account.settle(winner, charge(800, 200)))
    print("重复结算", account.settle(winner, charge(800, 200)))
    print("可用毫点", account.free)
    print("允许下一笔", account.reserve("c", bound))
