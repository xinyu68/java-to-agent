from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationError


# region model
class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1)
    pages: int = Field(strict=True, ge=1)


class ImportBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date
    items: list[Source] = Field(min_length=1)


# endregion model


if __name__ == "__main__":
    row = {"title": "  索引  ", "pages": "3"}
    try:
        ImportBatch.model_validate({"day": "2026-03-01", "items": [row]})
    except ValidationError as exc:
        print([(e["loc"], e["type"]) for e in exc.errors()])
    batch = ImportBatch(day=date(2026, 3, 1), items=[Source(title="  索引  ", pages=3)])
    print(type(batch.model_dump()["day"]).__name__)
    print(batch.model_dump(mode="json"))
