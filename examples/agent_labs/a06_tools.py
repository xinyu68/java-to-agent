from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    order: str = Field(pattern=r"^[A-Z][0-9]{2}$")


def dispatch(name, payload, visible):
    registry = {"payment": lambda code: {"A17": "paid"}.get(code, "unknown")}
    if name not in registry:
        return "unavailable"
    try:
        args = Arguments.model_validate(payload)
    except ValidationError:
        return "invalid"
    if args.order not in visible:
        return "unavailable"
    return registry[name](args.order)


for data in [{"order": "A17"}, {"order": "A17", "owner": "bob"}, {"order": "B01"}]:
    print(dispatch("payment", data, {"A17"}))
