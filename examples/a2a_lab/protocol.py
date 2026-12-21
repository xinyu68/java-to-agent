"""A2A 1.0 HTTP+JSON 的文本单任务子集。仅验证本实验使用的字段。"""
from typing import Literal
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field

VERSION = "1.0"
MEDIA = "application/a2a+json"
CARD = "/.well-known/agent-card.json"
WAIT = "TASK_STATE_INPUT_REQUIRED"
DONE = "TASK_STATE_COMPLETED"
STOP = "TASK_STATE_CANCELED"
BUSY = "TASK_STATE_WORKING"
LOST = "TASK_STATE_FAILED"


class Fault(Exception):
    def __init__(self, reason, code=400):
        self.reason = reason
        self.code = code
        super().__init__(reason)


class Text(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=64)


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["ROLE_USER"]
    parts: list[Text] = Field(min_length=1, max_length=1)
    messageId: str = Field(min_length=1, max_length=80)
    taskId: str | None = Field(default=None, min_length=1, max_length=80)
    contextId: str | None = Field(default=None, min_length=1, max_length=80)


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Message


def card(role, origin):
    action = "核实预售订单" if role == "trade" else "核对预售日期"
    return {
        "name": role, "description": action, "version": "1.0.0",
        "supportedInterfaces": [{
            "url": origin, "protocolBinding": "HTTP+JSON", "protocolVersion": VERSION,
        }],
        "capabilities": {"streaming": False, "pushNotifications": False},
        "securitySchemes": {"demo": {"httpAuthSecurityScheme": {"scheme": "Bearer"}}},
        "securityRequirements": [{"schemes": {"demo": {"list": []}}}],
        "defaultInputModes": ["text/plain"], "defaultOutputModes": ["text/plain"],
        "skills": [{"id": role, "name": action, "description": action, "tags": ["order"]}],
    }


# region discover
def discover(http, origin, role):
    # origin 来自启动器分配的可信回环地址，读取公开卡片时不带令牌。
    response = http.get(origin + CARD, headers={"A2A-Version": VERSION})
    response.raise_for_status()
    info = response.json()
    for entry in info["supportedInterfaces"]:
        if (entry["protocolBinding"] == "HTTP+JSON" and entry["protocolVersion"] == VERSION
                and entry["url"] == origin and any(s["id"] == role for s in info["skills"])):
            return entry["url"]
    raise ValueError("缺少匹配的地址、协议或技能")
# endregion discover


def headers(token):
    return {"A2A-Version": VERSION, "Content-Type": MEDIA, "Accept": MEDIA,
            "Authorization": "Bearer " + token}


# region send
def payload(text, task=None):
    message = {"messageId": uuid4().hex, "role": "ROLE_USER", "parts": [{"text": text}]}
    if task is not None:
        message.update(taskId=task["id"], contextId=task["contextId"])
    return {"message": message}


def send(http, origin, token, text, task=None):
    response = http.post(origin + "/message:send", headers=headers(token), json=payload(text, task))
    response.raise_for_status()
    result = response.json()["task"]
    if task and (result["id"], result["contextId"]) != (task["id"], task["contextId"]):
        raise ValueError("回包不属于当前任务")
    return result
# endregion send


def cancel(http, origin, token, task):
    response = http.post(origin + "/tasks/" + task["id"] + ":cancel",
                         headers=headers(token), json={})
    response.raise_for_status()
    result = response.json()
    if (result["id"], result["contextId"], result["status"]["state"]) != (
        task["id"], task["contextId"], STOP
    ):
        raise ValueError("未确认取消")
    return result


def read(http, origin, token, task_id):
    response = http.get(origin + "/tasks/" + task_id, headers=headers(token))
    response.raise_for_status()
    return response.json()


def client():
    return httpx.Client(trust_env=False, timeout=6.0, follow_redirects=False)
