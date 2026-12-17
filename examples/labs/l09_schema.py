from pydantic import BaseModel, ConfigDict, ValidationError


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    found: bool
    quote: str | None


schema = Finding.model_json_schema()
print(schema["required"], schema["additionalProperties"])
for raw in ['{"found":false,"quote":null}', '{"found":false}']:
    try:
        print(Finding.model_validate_json(raw))
    except ValidationError as exc:
        print(exc.errors()[0]["type"])
