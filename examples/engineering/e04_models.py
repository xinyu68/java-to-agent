from pydantic import BaseModel, ConfigDict, Field, ValidationError


class DocumentIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    pages: int = Field(ge=1)
    source: str | None = None
    tags: list[str] = Field(default_factory=list)


if __name__ == "__main__":
    doc = DocumentIn.model_validate({"title": "  检索  ", "pages": "3"})
    print(doc.title, doc.pages, type(doc.pages).__name__)
    try:
        DocumentIn.model_validate({"title": " ", "pages": 0, "typo": True})
    except ValidationError as exc:
        for problem in exc.errors():
            print(problem["loc"], problem["type"])
