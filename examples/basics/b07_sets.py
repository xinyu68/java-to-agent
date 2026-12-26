# region unique
orders = ["美式", "拿铁", "美式"]
drinks = set(orders)
print(len(orders))
print(len(drinks))
print("美式" in drinks)
print("红茶" not in drinks)
# endregion unique

# region literal
drinks = {"美式", "拿铁", "美式"}
print(drinks == {"拿铁", "美式"})
print(len(set()))
print(type({}))
print(type(set()))
# endregion literal

# region add
drinks = set()
drinks.add("美式")
drinks.add("美式")
print(len(drinks))

drinks.update(["拿铁", "美式", "红茶"])
print(len(drinks))
print("红茶" in drinks)
# endregion add

# region strings
one_tag = set()
one_tag.add("DB")
print(sorted(one_tag))

characters = set()
characters.update("DB")
print(sorted(characters))

many_tags = set()
many_tags.update(["DB", "AI"])
print(sorted(many_tags))
# endregion strings

# region discard
drinks = {"美式", "拿铁", "红茶"}
drinks.remove("红茶")
drinks.discard("红茶")
print("红茶" in drinks)
print(len(drinks))
# endregion discard

# region order
orders = [
    "美式",
    "拿铁",
    "美式",
    "红茶",
    "拿铁",
]
seen = set()
unique = []

for name in orders:
    if name in seen:
        continue
    seen.add(name)
    unique.append(name)

print(unique)
# endregion order

# region intersection
paid = {"A17", "B02", "C09"}
delivered = {"B02", "C09", "D06"}
print(sorted(paid & delivered))
print(sorted(paid | delivered))
# endregion intersection

# region difference
paid = {"A17", "B02", "C09"}
delivered = {"B02", "C09", "D06"}
print(sorted(paid - delivered))
print(sorted(delivered - paid))
print(sorted(paid ^ delivered))
# endregion difference

# region subset
required = {"title", "text"}
row = {
    "title": "报销",
    "text": "",
    "source": "手册",
}
fields = set(row)
print(sorted(fields))
print(required <= fields)
print(sorted(required - fields))
# endregion subset

# region frozen
first = frozenset(["AI", "DB", "AI"])
second = frozenset(["DB", "AI"])
print(first == second)

groups = {first: "智能检索"}
print(groups[second])
# endregion frozen
