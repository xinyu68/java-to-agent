"""只把必要的、已核实的字段交给规则专员。"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ref: str
    kind: Literal["普通", "预售"]


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ref: str
    rule: Literal["A1", "A2"]


def project(state):
    if state["delivery"] != "empty":
        raise ValueError("还不能查规则")
    return Request(ref=state["job"], kind=state["kind"])


def accept(request, raw):
    reply = Reply.model_validate(raw)
    if reply.ref != request.ref:
        raise ValueError("任务不匹配")
    if reply.rule != {"普通": "A1", "预售": "A2"}[request.kind]:
        raise ValueError("规则不适用")
    return reply.rule


if __name__ == "__main__":
    state = {"owner": "alice", "job": "J7", "order": "A17",
             "kind": "普通", "delivery": "empty"}
    request = project(state)
    print(request.model_dump())
    for answer in [{"ref": "J7", "rule": "A1"}, {"ref": "J8", "rule": "A1"},
                   {"ref": "J7", "rule": "A2"}, {"ref": "J7", "rule": "A1", "owner": "bob"}]:
        try:
            print(accept(request, answer))
        except ValidationError as exc:
            print(exc.errors()[0]["type"])
        except ValueError as exc:
            print(exc)
