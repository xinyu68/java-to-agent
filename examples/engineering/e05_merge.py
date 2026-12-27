from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)


class Upload(BaseModel):
    tags: list[str] = Field(default_factory=list)
    public: bool = False
    source: str | None = None

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, items: list[str]) -> list[str]:
        cleaned = [item.strip() for item in items if item.strip()]
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def require_source(self) -> Self:
        if self.public and not (self.source or "").strip():
            raise ValueError("公开文档需要来源")
        return self


class UploadPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tags: list[str] = Field(default_factory=list)
    public: bool = False
    source: str | None = None


def apply_patch(old: Upload, raw: dict) -> Upload:
    patch = UploadPatch.model_validate(raw)
    changes = patch.model_dump(exclude_unset=True)
    candidate = old.model_dump() | changes
    return Upload.model_validate(candidate)


if __name__ == "__main__":
    draft = Upload(source="手册", tags=["AI"])
    current = apply_patch(draft, {"public": True})
    print(current.model_dump())
    try:
        current = apply_patch(current, {"source": None})
    except ValidationError as exc:
        problem = exc.errors()[0]
        print(problem["loc"], problem["type"])
    print(current.public, current.source)
    print(apply_patch(current, {"public": False, "source": None}).model_dump())

    for raw in ({}, {"tags": []}, {"tags": [" Java", "Java", " "]}, {"publci": True}):
        try:
            print(apply_patch(current, raw).tags)
        except ValidationError as exc:
            problem = exc.errors()[0]
            print(problem["loc"], problem["type"])
    print(current.tags)
