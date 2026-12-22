# region basic
from typing import Self

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator


class Finding(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    found: bool
    quote: str | None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.found and not (self.quote or "").strip():
            raise ValueError("命中时需要原句")
        if not self.found and self.quote is not None:
            raise ValueError("无依据时只能返回 null")
        return self


body = "查询支持分页。默认值未说明。"
sentences = {s.strip() + "。" for s in body.split("。") if s.strip()}
for quote in [None, "每页默认 100 条。", "查询支持分页。"]:
    try:
        item = Finding(found=True, quote=quote)
        print("可定位" if item.quote in sentences else "缺少原文")
    except ValidationError:
        print("字段冲突")
# endregion basic


# region verify
def verify(sources, version, topic, result):
    if not result.found:
        return "资料不足"
    quote = result.quote
    if quote not in sources.get(version, ()):
        return "引文或版本不符"
    if topic != "能否导出":
        return "资料不足"
    rules = {version + "允许导出。": "允许", version + "禁止导出。": "禁止"}
    return rules.get(quote, "资料不足")


sources = {"旧版": {"旧版允许导出。"}, "新版": {"新版禁止导出。"}}
for candidate in ["旧版允许导出。", "允许导出", "新版禁止导出。"]:
    result = Finding(found=True, quote=candidate)
    print(candidate, verify(sources, "新版", "能否导出", result))
print(verify(sources, "新版", "导出上限", Finding(found=True, quote="新版禁止导出。")))
# endregion verify
