"""固定教学分桶。存量任务保留受理时的版本，新任务读取当前放量比例。"""


def assign(slot, percent):
    if not 0 <= slot < 100 or not 0 <= percent <= 100:
        raise ValueError("范围错误")
    return "v2" if slot < percent else "v1"


def experiment(percent):
    versions = [assign(i, percent) for i in range(100)]
    # 每十个样本有一个 T30。故障只在 v2 的 T30 上触发。
    errors = sum(v == "v2" and i % 10 == 9 for i, v in enumerate(versions))
    next_percent = 0 if errors else percent
    return 100 - errors, versions[0], assign(0, next_percent)


if __name__ == "__main__":
    for percent in (0, 10, 50, 100):
        passed, existing, new = experiment(percent)
        print(f"灰度 {percent}% 正确 {passed}/100 存量 {existing} 新任务 {new}")
