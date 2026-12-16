from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

app = FastAPI()
engine = create_engine("sqlite://", poolclass=StaticPool,
                       connect_args={"check_same_thread": False})
with engine.begin() as connection:
    connection.execute(text("CREATE TABLE docs (title TEXT UNIQUE NOT NULL)"))


def get_session():
    with Session(engine) as session:
        yield session


@app.post("/batch")
def batch(titles: list[str], session: Annotated[Session, Depends(get_session)]):
    try:
        with session.begin():
            for title in titles:
                session.execute(text("INSERT INTO docs(title) VALUES (:t)"), {"t": title})
    except IntegrityError as exc:
        raise HTTPException(409, "标题冲突") from exc
    return {"count": len(titles)}


with TestClient(app) as client:
    assert client.post("/batch", json=["A", "A"]).status_code == 409
    assert client.post("/batch", json=["A", "B"]).status_code == 200
    with Session(engine) as session:
        print(session.scalar(text("SELECT count(*) FROM docs")))
engine.dispose()
