from e05_validation import Upload
from pydantic import BaseModel, ConfigDict, Field, ValidationError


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
