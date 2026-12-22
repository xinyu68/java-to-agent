"""离线实验。使用人工词表、自制只读工具与教学单价。"""
import asyncio
import math
from decimal import Decimal


# region sampling
def distribution(logits, temperature, top_p):
    if not logits or temperature <= 0 or not 0 < top_p <= 1:
        raise ValueError("只演示正温度和非空候选")
    peak = max(logits.values())
    weights = {t: math.exp((v - peak) / temperature) for t, v in logits.items()}
    total = sum(weights.values())
    selected = {}
    for token in sorted(weights, key=weights.get, reverse=True):
        selected[token] = weights[token]
        if sum(selected.values()) >= top_p * total:
            break
    return {k: round(v / sum(selected.values()), 4) for k, v in selected.items()}
# endregion sampling


# region parallel
async def read_batch(calls, allowed, read):
    ids = [cid for cid, _ in calls]
    if not 1 <= len(ids) <= 4 or any(not cid for cid in ids) or len(set(ids)) != len(ids):
        raise ValueError("调用批次无效")
    if any(type(doc) is not int or doc not in allowed for _, doc in calls):
        raise PermissionError("整批取消，尚未查询")
    async with asyncio.TaskGroup() as group:
        jobs = {cid: group.create_task(read(doc)) for cid, doc in calls}
    return [{"type": "function_call_output", "call_id": cid, "output": jobs[cid].result()}
            for cid in ids]
# endregion parallel


# region cost
def estimate(turns):
    # 每百万 token 的示例单价分别为 2、0.5、8，输入总数已包含缓存。
    if not turns or any(row is None for row in turns):
        return None
    cost = Decimal(0)
    for incoming, cached, outgoing in turns:
        if not 0 <= cached <= incoming or outgoing < 0:
            raise ValueError("用量字段不一致")
        cost += (incoming - cached) * 2 + cached * Decimal("0.5") + outgoing * 8
    return cost / 1_000_000
# endregion cost


async def demo():
    for temp in (1, 0.5):
        print(distribution({"分页": 2, "筛选": 1, "导出": 0}, temp, 0.8))
    order = []

    async def read(doc):
        if doc == 7:
            await asyncio.sleep(0)
        order.append(doc)
        return {7: "支持分页", 8: "上限五十条"}[doc]

    batch = await read_batch([("a", 7), ("b", 8)], {7, 8}, read)
    print(order, [(item["call_id"], item["output"]) for item in batch])
    print(estimate([(1000, 400, 100), (2000, 0, 50)]), estimate([(1000, 400, 100), None]))


if __name__ == "__main__":
    asyncio.run(demo())
