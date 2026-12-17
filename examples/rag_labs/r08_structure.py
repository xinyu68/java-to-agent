text = """# 到账
普通商品允许延迟十五分钟。
预售不适用上述时间，按发货日核对。
# 退款
审核通过后三个工作日内原路退回。"""

parents = {}
current = None
for line in text.splitlines():
    if line.startswith("# "):
        current = line[2:]
        parents[current] = []
    elif current and line:
        parents[current].append(line)

for name, children in parents.items():
    if any("预售" in part for part in children):
        print(name, len(children))
        print("".join(children))
