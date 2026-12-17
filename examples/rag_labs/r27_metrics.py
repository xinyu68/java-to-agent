from math import log2

gold = {"A1", "A2"}
top = list(dict.fromkeys(["A9", "A1", "A5"]))[:3]
ranks = [i for i, key in enumerate(top, 1) if key in gold]
dcg = sum(1 / log2(i + 1) for i in ranks)
ideal = sum(1 / log2(i + 1) for i in range(1, min(3, len(gold)) + 1))
rr = 1 / ranks[0] if ranks else 0
print(len(ranks) / len(gold), rr, round(dcg / ideal, 3))
