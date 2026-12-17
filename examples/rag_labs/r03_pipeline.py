gold = {"A1", "A2"}


def locate(candidates, context, accurate):
    if not gold.issubset(candidates):
        return "检查召回"
    if not gold.issubset(context):
        return "检查上下文"
    return "通过" if accurate else "检查生成"


print(locate(["A1", "A3"], ["A1"], False))
print(locate(["A1", "A2"], ["A1"], False))
print(locate(["A1", "A2"], ["A1", "A2"], False))
