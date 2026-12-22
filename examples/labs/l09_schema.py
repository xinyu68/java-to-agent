# region basic
from pydantic import BaseModel, ConfigDict, ValidationError


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    found: bool
    quote: str | None


if __name__ == "__main__":
    schema = Finding.model_json_schema()
    print(schema["required"], schema["additionalProperties"])
    for raw in ['{"found":false,"quote":null}', '{"found":false}']:
        try:
            print(Finding.model_validate_json(raw))
        except ValidationError as exc:
            print(exc.errors()[0]["type"])
# endregion basic


# region gate
def decode(response):
    if response["status"] != "completed":
        return "未完成", None
    parts = [part for item in response["output"] if item["type"] == "message"
             for part in item["content"]]
    if any(part["type"] == "refusal" for part in parts):
        return "拒答", None
    if len(parts) != 1 or parts[0]["type"] != "output_text":
        raise ValueError("本接口只接受一个 JSON 文本块")
    item = Finding.model_validate_json(parts[0]["text"])
    return ("命中" if item.found else "无依据"), item


if __name__ == "__main__":
    text = {"type": "output_text", "text": '{"found":false,"quote":null}'}
    message = {"type": "message", "content": [text]}
    sample = {"status": "completed", "output": [message]}
    print(decode(sample))
    print(decode({**sample, "status": "incomplete"}))
    message["content"].append({"type": "refusal", "refusal": "拒绝"})
    print(decode(sample))
# endregion gate
