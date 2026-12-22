from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

app = FastAPI()
calls = []


def reader(x_reader: Annotated[str, Header()]) -> str:
    calls.append(x_reader)
    return x_reader


def allowed(name: Annotated[str, Depends(reader)]) -> None:
    if name == "guest":
        raise HTTPException(403, "访客没有权限")


@app.get("/documents", dependencies=[Depends(allowed)])
def documents(name: Annotated[str, Depends(reader)]):
    return {"reader": name}


def verify():
    calls.clear()
    with TestClient(app) as client:
        assert client.get("/documents").status_code == 422
        assert client.get("/documents", headers={"X-Reader": "guest"}).status_code == 403
        result = client.get("/documents", headers={"X-Reader": "alice"})
        assert result.json() == {"reader": "alice"}
        print(result.json(), calls)
        assert calls == ["guest", "alice"]
        again = client.get("/documents", headers={"X-Reader": "alice"})
        assert again.json() == result.json()
        print(again.json(), calls)
        assert calls == ["guest", "alice", "alice"]


if __name__ == "__main__":
    verify()
