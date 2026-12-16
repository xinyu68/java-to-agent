from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.testclient import TestClient

app = FastAPI()
bearer = HTTPBearer(auto_error=False)
tokens = {"demo-a": "alice", "demo-b": "bob"}
records = {("alice", 7): "私人笔记"}


def current_user(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    user = tokens.get(auth.credentials) if auth else None
    if user is None:
        raise HTTPException(401, "凭据无效", headers={"WWW-Authenticate": "Bearer"})
    return user


@app.get("/documents/{doc_id}")
def document(doc_id: int, owner: Annotated[str, Depends(current_user)]):
    title = records.get((owner, doc_id))
    if title is None:
        raise HTTPException(404, "文档不存在")
    return {"title": title}


with TestClient(app) as client:
    for token, expected in [("", 401), ("demo-a", 200), ("demo-b", 404)]:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        result = client.get("/documents/7", headers=headers)
        print(result.status_code)
        assert result.status_code == expected
