from pydantic import BaseModel, ConfigDict, Field, ValidationError


class DocumentV1(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    pages: int


class DocumentV2(DocumentV1):
    aliases: list[str] = Field(default_factory=list)


if __name__ == "__main__":
    for raw in (
        '{"title":"A","pages":1}',
        '{"title":"A","pages":1,"aliases":[]}',
        '{"title":"A","pages":1,"aliases":null}',
    ):
        try:
            doc = DocumentV2.model_validate_json(raw)
        except ValidationError as exc:
            error = exc.errors()[0]
            print(error["loc"], error["type"])
        else:
            print(doc.aliases, "aliases" in doc.model_fields_set)
            print(doc.model_dump_json(exclude_unset=True))

    old = DocumentV2(title="A", pages=1)
    full = old.model_dump()
    partial = old.model_dump(exclude_unset=True)
    print("aliases" in DocumentV2.model_validate(full).model_fields_set)
    print("aliases" in DocumentV2.model_validate(partial).model_fields_set)
    try:
        DocumentV1.model_validate(full)
    except ValidationError as exc:
        print(exc.errors()[0]["type"])
