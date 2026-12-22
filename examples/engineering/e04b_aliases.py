from e04_models import DocumentIn
from pydantic import Field, ValidationError


class DocumentV2(DocumentIn):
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
            problem = exc.errors()[0]
            print(problem["loc"], problem["type"])
        else:
            print(doc.aliases, "aliases" in doc.model_fields_set)
            print(doc.model_dump_json(exclude_unset=True))
