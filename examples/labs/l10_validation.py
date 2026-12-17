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
