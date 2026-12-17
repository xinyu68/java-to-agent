proof = {"A10": "接口查询支持分页。每页最多 50 条，默认 10 条。"}


def locate(key, quote):
    if key not in proof or not quote.strip():
        return "拒绝"
    start = proof[key].find(quote)
    return "拒绝" if start < 0 else proof[key][start:start + len(quote)]


print(locate("A99", "默认 10 条"))
print(locate("A10", "默认 50 条"))
print(locate("A10", "最多 50 条"))
