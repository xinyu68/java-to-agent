"""离线模拟批量写入、错序结果、版本隔离和撤权。"""
import math


# region batch
def align(ids, results, dimension):
    if not ids or len(set(ids)) != len(ids) or dimension <= 0:
        raise ValueError("先核对批次")
    rows = {}
    for index, vector in results:
        if type(index) is not int or not 0 <= index < len(ids) or index in rows:
            raise ValueError("位置越界或重复")
        if len(vector) != dimension or not all(map(math.isfinite, vector)):
            raise ValueError("维度或数值异常")
        norm = math.hypot(*vector)
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("无法归一化")
        rows[index] = tuple(v / norm for v in vector)
    if len(rows) != len(ids):
        raise ValueError("缺少向量")
    return {key: rows[i] for i, key in enumerate(ids)}
# endregion batch


# region cache
def cached(cache, scope, query, live):
    # scope 由服务端构建。live 在同一可信快照中返回当前用户仍可读的片段及版本。
    keys = cache.get((scope, query))
    if not keys:
        return None
    units = live()
    if any(key not in units or units[key][0] != rev for key, rev in keys):
        return None
    return [units[key][1] for key, _ in keys]
# endregion cache


def demo():
    print(align(["A", "B"], [(1, [0, 1]), (0, [3, 4])], 2))
    scope = ("store", "alice", "acl-3", "index-5", "2026-06-01")
    query = "取消期限"
    saved = {(scope, query): [("A", 1)]}
    for visible in ({"A": (1, "十分钟")}, {"A": (2, "五分钟")}, {}):
        print(cached(saved, scope, query, lambda: visible))


if __name__ == "__main__":
    demo()
