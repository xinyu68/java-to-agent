"""教学接口仅支持单条用户消息、贪心解码和有上限的输出。"""

import json
import time
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    role: Literal["user"]
    content: str = Field(min_length=1, max_length=1800)


class Chat(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    messages: list[Message] = Field(min_length=1, max_length=1)
    model: str
    max_tokens: int = Field(default=16, ge=1, le=48)
    stream: bool = False


def create_app(engine):
    api = FastAPI(title="Local inference lab")

    # region health
    @api.get("/health")
    def health():
        return {"ready": True, "model": engine.name, "source": engine.source}

    @api.get("/v1/models")
    def models():
        return {"object": "list", "data": [{"id": engine.name, "object": "model",
                                           "created": 0, "owned_by": "workshop"}]}
    # endregion health

    # region request
    @api.post("/v1/chat/completions")
    def chat(item: Chat):
        if item.model != engine.name:
            raise HTTPException(404, "模型未加载")
        try:
            ids = engine.encode(item.messages[0].content)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if len(ids) + item.max_tokens > 512:
            raise HTTPException(422, "超出教学服务的上下文预算")
        info = {"id": "chatcmpl-" + uuid4().hex, "model": item.model, "created": int(time.time())}
        events = engine.generate(ids, item.max_tokens)
        # endregion request

        def summary(count, size):
            usage = None if engine.source == "fixture" else {
                "prompt_tokens": len(ids), "completion_tokens": count,
                "total_tokens": len(ids) + count,
            }
            return {"usage": usage, "lab": {"cache_bytes": size, "source": engine.source}}

        def finish(count):
            return "length" if count == item.max_tokens else "stop"

        if not item.stream:
            parts = []
            for text, count, size in events:
                if text is not None:
                    parts.append(text)
            message = {"role": "assistant", "content": "".join(parts)}
            return {**info, "object": "chat.completion", **summary(count, size),
                    "choices": [{"index": 0, "message": message, "finish_reason": finish(count)}]}

        # region stream
        def emit():
            for text, count, size in events:
                final = text is None
                delta = {} if final else {"content": text}
                event = {
                    **info,
                    "object": "chat.completion.chunk",
                    "choices": [{"index": 0, "delta": delta,
                                 "finish_reason": finish(count) if final else None}],
                }
                if final:
                    event.update(summary(count, size))
                yield "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(emit(), media_type="text/event-stream")
        # endregion stream

    return api
