from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Read(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    doc_id: int = Field(gt=0)


def dispatch(identity, selected, args, name="read_document"):
    if name != "read_document":
        return "未知工具"
    try:
        read = Read.model_validate(args)
    except ValidationError:
        return "参数错误"
    if read.doc_id != selected:
        return "超出任务"
    docs = {("alice", 7): "接口支持分页。", ("bob", 8): "未公开"}
    return docs.get((identity, read.doc_id), "无可见记录")


print(dispatch("alice", 7, {"doc_id": 7}, name="delete_document"))
print(dispatch("alice", 7, {"doc_id": 8, "owner": "bob"}))
print(dispatch("alice", 7, {"doc_id": 8}))
print(dispatch("alice", 8, {"doc_id": 8}))
print(dispatch("alice", 7, {"doc_id": 7}))
