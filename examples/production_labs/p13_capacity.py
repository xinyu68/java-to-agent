"""用稳定负载估算吞吐上界和超出处理能力的工作量。"""


def estimate(arrivals, seconds, calls, slots, model_qps, horizon=60):
    if min(seconds, calls) <= 0 or min(arrivals, slots, model_qps, horizon) < 0:
        raise ValueError("容量参数无效")
    worker_rate = slots / seconds
    model_rate = model_qps / calls
    limit = min(worker_rate, model_rate)
    excess = max(0, arrivals - limit) * horizon
    return limit, excess


if __name__ == "__main__":
    demand, duration, per_task = 20, 10, 4
    print("目标在途", demand * duration, "模型调用每秒", demand * per_task)
    for slots, qps in [(200, 30), (400, 30), (100, 80), (200, 80)]:
        rate, extra = estimate(demand, duration, per_task, slots, qps)
        print(slots, qps, "最多每秒", rate, "一分钟超额", extra)
    print("12 单场景", *estimate(12, 5, 3, 50, 24))
