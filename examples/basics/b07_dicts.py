# region lookup
prices = {"美式": 12, "拿铁": 16}
print(prices["拿铁"])
print(len(prices))
# endregion lookup

# region write
prices = {}
prices["美式"] = 12
prices["拿铁"] = 16
print(prices)

prices["美式"] = 14
print(prices)
print(len(prices))
# endregion write

# region missing
prices = {
    "美式": 12,
    "茶水": 0,
    "新品": None,
}
print(prices.get("茶水", "未上架"))
print(prices.get("新品", "未上架"))
print(prices.get("可可", "未上架"))
print("可可" in prices)
# endregion missing

# region membership
prices = {"美式": 12, "拿铁": 16}
print("拿铁" in prices)
print(16 in prices)
print(16 in prices.values())
# endregion membership

# region edit
prices = {"美式": 12, "拿铁": 16}
prices.update({"拿铁": 18, "红茶": 10})
print(prices)

old_price = prices.pop("拿铁")
print(old_price)
del prices["美式"]
print(prices)
# endregion edit

# region pairs
prices = {"美式": 12, "拿铁": 16}
for name, price in prices.items():
    print(name, price, "元")
# endregion pairs

# region count
orders = ["美式", "拿铁", "美式"]
counts = {}
for name in orders:
    previous = counts.get(name, 0)
    counts[name] = previous + 1

print(counts)
# endregion count

# region composite
titles = {}
titles[("甲", 7)] = "接口"
titles[("乙", 7)] = "索引"
print(titles[("甲", 7)])
print(titles[("乙", 7)])
# endregion composite

# region equal
number = 1
flag = True
labels = {number: "第一份"}
labels[flag] = "第二份"
print(number == flag)
print(len(labels))
print(labels[1])
# endregion equal

# region groups
rows = [
    ("甲", 7, "初稿"),
    ("乙", 7, "独立版本"),
    ("甲", 7, "修订"),
]
versions = {}
for owner, number, title in rows:
    key = (owner, number)
    group = versions.setdefault(key, [])
    group.append(title)

print(versions[("甲", 7)])
print(versions.get(("丙", 7), []))
print(len(versions))
# endregion groups
