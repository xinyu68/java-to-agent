from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator


class Upload(BaseModel):
    tags: list[str] = Field(default_factory=list)
    public: bool = False
    source: str | None = None

    @field_validator("tags")
    @classmethod
    def unique_tags(cls, items: list[str]) -> list[str]:
        return list(dict.fromkeys(t.strip() for t in items if t.strip()))

    @model_validator(mode="after")
    def require_source(self) -> Self:
        if self.public and not (self.source or "").strip():
            raise ValueError("公开文档需要来源")
        return self


if __name__ == "__main__":
    item = Upload(tags=[" AI", "AI", " ", "Java"])
    print(item.model_dump(exclude_unset=True))
    print(item.model_dump_json())
