rows = [
    ("E10086", "A6", "A10", "A6"),
    ("扣款未到账", "A1", "A1", "A3"),
]
before = after = 0
for label, target, old, new in rows:
    before += old == target
    after += new == target
    if (old == target) != (new == target):
        print(label, "改善" if new == target else "退化")
print(before, after)
