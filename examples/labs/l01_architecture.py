def cite(body: str, candidate: str) -> str:
    quote = candidate.strip()
    if not quote or quote not in body:
        return "未找到原句"
    return f"原文：{quote}"


document = "接口查询支持分页。"
for proposed in ["接口查询支持分页。", "每页最多 100 条。", "可分页查询。"]:
    print(cite(document, proposed))
