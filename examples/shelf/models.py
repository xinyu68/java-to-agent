from pydantic import BaseModel, ConfigDict, Field, field_validator


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=65536)

    @field_validator("title", "body")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("字段不能全是空白")
        return value


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=100)
    title_only: bool = False
    limit: int = Field(default=10, ge=1, le=50, strict=True)


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str


class Detail(Summary):
    body: str
