# region actor
"""本机课堂身份。每次构建应用得到独立的合成文档。"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, StringConstraints


@dataclass(frozen=True)
class Actor:
    tenant: str
    user: str
    role: str


actors = {
    "a-read": Actor("A", "alice", "reader"),
    "a-write": Actor("A", "alice", "editor"),
    "b-write": Actor("B", "alice", "editor"),
    "bob-write": Actor("A", "bob", "editor"),
}
bearer = HTTPBearer(auto_error=False)


def current_user(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    actor = actors.get(auth.credentials) if auth else None
    if actor is None:
        raise HTTPException(401, "凭据无效", headers={"WWW-Authenticate": "Bearer"})
    return actor
# endregion actor


# region routes
class Rename(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


User = Annotated[Actor, Depends(current_user)]


def create_app():
    app = FastAPI()
    records = {("A", "alice", 7): "旧标题"}

    def visible_key(actor, doc_id):
        key = (actor.tenant, actor.user, doc_id)
        if key not in records:
            raise HTTPException(404, "文档不存在")
        return key

    @app.get("/documents/{doc_id}")
    def read(doc_id: int, actor: User):
        return {"title": records[visible_key(actor, doc_id)]}

    @app.patch("/documents/{doc_id}", status_code=204)
    def rename(doc_id: int, draft: Rename, actor: User):
        if actor.role != "editor":
            raise HTTPException(403, "没有编辑权限")
        key = visible_key(actor, doc_id)
        records[key] = draft.title
        return Response(status_code=204)

    return app
# endregion routes


# region check
def verify():
    url = "/documents/7"
    owner = {"Authorization": "Bearer a-write"}
    with TestClient(create_app()) as api:
        for token, status in [
            ("", 401),
            ("a-read", 403),
            ("b-write", 404),
            ("bob-write", 404),
            ("a-write", 204),
        ]:
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            reply = api.patch(url, headers=headers, json={"title": "新标题"})
            assert reply.status_code == status
            if status == 401:
                assert reply.headers["WWW-Authenticate"] == "Bearer"
            if status == 204:
                assert reply.content == b""
            actual = api.get(url, headers=owner).json()["title"]
            assert actual == ("新标题" if status == 204 else "旧标题")
            print(token or "无凭据", status, actual)


if __name__ == "__main__":
    verify()
# endregion check
