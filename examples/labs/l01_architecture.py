# region basic
def cite(body: str, candidate: str) -> str:
    quote = candidate.strip()
    if not quote or quote not in body:
        return "未找到原句"
    return f"原文：{quote}"


document = "接口查询支持分页。"
for proposed in ["接口查询支持分页。", "每页最多 100 条。", "可分页查询。"]:
    print(cite(document, proposed))
# endregion basic


# region versions
def export_answer(body, version):
    choices = {version + action + "。": action for action in ("允许导出", "禁止导出")}
    sentences = {part.strip() + "。" for part in body.split("。") if part.strip()}
    matches = sentences.intersection(choices)
    if len(matches) != 1:
        return {"能否导出": None, "原句": None, "上限": None}
    quote = matches.pop()
    return {"能否导出": choices[quote], "原句": quote, "上限": None}


body = "旧版允许导出。新版禁止导出。"
print(export_answer(body, "新版"))
# endregion versions
