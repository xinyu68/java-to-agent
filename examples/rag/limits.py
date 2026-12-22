"""分页问答的可替换回调。只识别本实验约定的问句和条款语法。"""
import re

QUESTION = "接口查询分页默认返回多少条？每页最多多少条？"


def page_limits(question, items):
    if question not in {QUESTION, "分页默认值和上限分别是多少？"}:
        return {"mode": "empty", "answer": "不支持该问法。", "sources": []}
    fields = {
        "默认": r"(?:接口)?(?:查询)?分页默认返回 ([1-9]\d*) 条。",
        "上限": r"每页最多 ([1-9]\d*) 条。",
    }
    lines, sources = [], []
    for field, pattern in fields.items():
        values = {}
        for item in items:
            for sentence in re.split(r"(?<=。)", item["quote"]):
                if match := re.fullmatch(pattern, sentence.strip()):
                    values.setdefault(match[1], {"field": field, "key": item["key"],
                                                 "quote": match[0]})
        if len(values) != 1:
            lines.append(f"{field}有冲突" if values else f"{field}未知")
            continue
        value, source = next(iter(values.items()))
        lines.append(f"{field} {value} 条 [{source['key']}]")
        sources.append(source)
    return {"mode": "rules", "answer": "，".join(lines), "sources": sources}
