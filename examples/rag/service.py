"""独立的本地 RAG 教学服务。同步路由由 FastAPI 放入线程池。"""
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Literal

import numpy as np
from fastapi import HTTPException
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DDL, Date, Integer, LargeBinary, Text, delete, event, or_, select
from sqlalchemy.orm import Mapped, mapped_column

from shelf.app import create_app
from shelf.database import Base, Document
from shelf.routes import Database, User, require_document

from .bench import report
from .core import Chunk, retrieve, split
from .neural import FILES


class Part(Base):
    __tablename__ = "rag_parts"
    doc_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    offset: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[str] = mapped_column(Text)
    since: Mapped[date] = mapped_column(Date)
    until: Mapped[date | None] = mapped_column(Date)
    revision: Mapped[str | None]
    vector: Mapped[bytes | None] = mapped_column(LargeBinary)


event.listen(Part.__table__, "after_create", DDL("""
    CREATE TRIGGER rag_cleanup AFTER DELETE ON documents
    BEGIN DELETE FROM rag_parts WHERE doc_id = OLD.id; END
"""))


class IndexPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    since: date = Field(default_factory=date.today)
    until: date | None = None


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=280)
    limit: int = Field(default=3, ge=1, le=6, strict=True)


def build(database=None, models=None, generator=None):
    path = database or Path(__file__).resolve().parents[1] / "data" / "rag.sqlite3"
    app = create_app(path)
    revision = FILES["bge-small-zh-v1.5"][0]

    @app.post("/documents/{doc_id}/index")
    def index(doc_id: int, user: User, session: Database, plan: IndexPlan = IndexPlan()):
        if plan.until and plan.until <= plan.since:
            raise HTTPException(422, "失效日应晚于生效日")
        doc = require_document(doc_id, user, session)
        title, body = doc.title, doc.body
        session.rollback()  # 生成向量时不占用读事务。
        if len(body) > 8000:
            raise HTTPException(413, "本机实验只处理 8000 字符以内的文档")
        parts = list(split(body))
        matrix = models.encode([title + "\n" + t for _, t in parts]) if models else None
        with session.begin():
            session.execute(delete(Part).where(Part.doc_id == doc_id))
            require_document(doc_id, user, session)
            for i, (start, text) in enumerate(parts):
                blob = matrix[i].astype("<f4").tobytes() if models else None
                session.add(Part(doc_id=doc_id, offset=start, content=text, vector=blob,
                                 revision=revision if models else None, **plan.model_dump()))
        return {"count": len(parts), "vector": models is not None}

    @app.get("/documents/{doc_id}/chunks")
    def chunks(doc_id: int, user: User, session: Database):
        require_document(doc_id, user, session)
        rows = session.scalars(select(Part).where(Part.doc_id == doc_id).order_by(Part.offset))
        return [{"offset": p.offset, "body": p.content, "since": p.since, "until": p.until}
                for p in rows]

    def find(mode, query, user, session):
        neural = mode != "keyword"
        if neural and not models:
            raise HTTPException(503, "未启用本地向量与重排模型")
        day = date.today()
        rows = session.execute(
            select(Part, Document.title).join(Document, Document.id == Part.doc_id)
            .where(Document.owner == user, Part.since <= day,
                   or_(Part.until.is_(None), Part.until > day))
            .order_by(Part.doc_id, Part.offset).limit(501)
        ).all()
        if len(rows) > 500:
            raise HTTPException(413, "超过本机教学候选上限")
        docs, vectors = [], []
        for part, title in rows:
            docs.append(Chunk(f"{part.doc_id}@{part.offset}", title, part.content, user))
            if neural:
                if part.revision != revision or part.vector is None:
                    raise HTTPException(409, "有文档需重新索引")
                vectors.append(np.frombuffer(part.vector, dtype="<f4"))
        session.rollback()
        if not docs:
            return []
        trace = retrieve(query.question, docs, models if neural else None, vectors)
        route = {"keyword": "bm25", "vector": "vector", "hybrid": "hybrid", "rerank": "rerank"}
        scores = trace[route[mode]]
        by_key = {d.key: d for d in docs}
        return [{"key": key, "score": score, "title": by_key[key].title,
                 "quote": by_key[key].body} for key, score in list(scores.items())[:query.limit]]

    @app.post("/search/{mode}")
    def search(mode: Literal["keyword", "vector", "hybrid", "rerank"],
               q: Query, user: User, session: Database):
        return find(mode, q, user, session)

    def respond(q, user, session):
        items = find("rerank" if models else "keyword", q, user, session)
        if not items:
            return {"mode": "empty", "answer": "资料不足。", "sources": []}
        if generator:
            return generator(q.question, items)
        return {"mode": "extract", "answer": "候选原文：" + items[0]["quote"], "sources": items}

    @app.post("/rag/ask")
    def ask(q: Query, user: User, session: Database):
        return respond(q, user, session)

    @app.post("/rag/stream", response_class=EventSourceResponse)
    def stream(q: Query, user: User, session: Database) -> Iterator[ServerSentEvent]:
        try:
            result = respond(q, user, session)
        except HTTPException as exc:
            yield ServerSentEvent(event="failed", data={"code": exc.status_code})
            return
        yield ServerSentEvent(event="sources", data=result["sources"])
        for i in range(0, len(result["answer"]), 16):
            yield ServerSentEvent(event="chunk", data={"text": result["answer"][i:i+16]})
        yield ServerSentEvent(event="done", data={"mode": result["mode"]})

    @app.post("/evaluation/run")
    def evaluate(user: User):
        return report()["metrics"]  # 只读固定样本，不发送用户数据。

    return app
