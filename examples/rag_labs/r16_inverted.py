import re
from collections import defaultdict


def analyze(text):
    for s in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*|[\u4e00-\u9fff]+", text.lower()):
        if s.isascii() or len(s) == 1:
            yield s
        else:
            for i in range(len(s) - 1):
                yield s[i:i + 2]


index = defaultdict(set)
for key, text in {"A6": "E10086 查询超时", "A10": "查询支持分页"}.items():
    for token in analyze(text):
        index[token].add(key)

print(list(analyze("R02-v1 订单查询")))
print(sorted(index["查询"]))
print(sorted(index["查询"] & index["超时"]))
