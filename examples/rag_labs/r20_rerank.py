before = ["A3", "A1", "A5"]
scores = [-2.6417, 2.6865, -3.4176]
pairs = list(zip(before, scores, strict=True))
print("融合", before)
print("重排", [k for k, s in sorted(pairs, key=lambda x: -x[1])])
