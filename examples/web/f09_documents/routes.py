from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict

from . import service
from .repository import MemoryStore


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str


def reader(x_reader: Annotated[str, Header(min_length=1)]) -> str:
    return x_reader


Reader = Annotated[str, Depends(reader)]


def build_router(store: MemoryStore) -> APIRouter:
    router = APIRouter(prefix="/documents")

    @router.post("", response_model=View, status_code=201)
    def add(draft: Draft, owner: Reader):
        try:
            return service.create(store, owner, draft.title)
        except service.EmptyTitle as exc:
            raise HTTPException(422, "文档标题无效") from exc

    @router.get("/{document_id}", response_model=View)
    def detail(document_id: int, owner: Reader):
        try:
            return service.find(store, owner, document_id)
        except service.MissingDocument as exc:
            raise HTTPException(404, "文档不存在") from exc

    return router
