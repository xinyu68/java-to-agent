from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from .access import current_user
from .database import Document, get_session
from .models import Detail, Draft, Search, Summary

router = APIRouter(prefix="/documents", tags=["文档"])
User = Annotated[str, Depends(current_user)]
Database = Annotated[Session, Depends(get_session)]
MAX_UPLOAD = 65536


def store(draft: Draft, owner: str, session: Session) -> Detail:
    with session.begin():
        record = Document(owner=owner, title=draft.title.strip(), body=draft.body)
        session.add(record)
        session.flush()
        result = Detail.model_validate(record)
    return result


def require_document(doc_id: int, owner: str, session: Session) -> Document:
    statement = select(Document).where(Document.owner == owner, Document.id == doc_id)
    record = session.scalar(statement)
    if record is None:
        raise HTTPException(404, "文档不存在")
    return record


@router.post("", status_code=201)
def create(draft: Draft, owner: User, session: Database) -> Detail:
    return store(draft, owner, session)


@router.get("", response_model=list[Summary])
def list_documents(owner: User, session: Database,
                   limit: Annotated[int, Query(ge=1, le=50)] = 10,
                   offset: Annotated[int, Query(ge=0)] = 0):
    statement = select(Document).where(Document.owner == owner).order_by(Document.id.desc())
    return session.scalars(statement.offset(offset).limit(limit)).all()


@router.post("/upload", status_code=201)
def upload(file: UploadFile, owner: User, session: Database) -> Detail:
    source = Path((file.filename or "").replace("\\", "/"))
    if source.suffix.lower() not in {".md", ".txt"}:
        raise HTTPException(415, "只支持 Markdown 或纯文本")
    content = file.file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        raise HTTPException(413, "文件超过 64 KiB")
    try:
        text = content.decode("utf-8-sig")
        first = text.partition("\n")[0].strip()
        title = first[2:].strip() if first.startswith("# ") else source.stem
        draft = Draft(title=title, body=text)
    except UnicodeDecodeError as exc:
        raise HTTPException(422, "请使用 UTF-8 编码") from exc
    except ValidationError as exc:
        raise HTTPException(422, "请检查标题长度和正文内容") from exc
    return store(draft, owner, session)


@router.post("/search", response_model=list[Summary])
def search(criteria: Search, owner: User, session: Database):
    match = Document.title.contains(criteria.query, autoescape=True)
    if not criteria.title_only:
        match = or_(match, Document.body.contains(criteria.query, autoescape=True))
    statement = select(Document).where(Document.owner == owner, match)
    return session.scalars(statement.order_by(Document.id.desc()).limit(criteria.limit)).all()


# region stats
@router.get("/stats")
def stats(owner: User, session: Database) -> dict[str, int]:
    statement = select(func.count()).select_from(Document).where(Document.owner == owner)
    return {"total": session.execute(statement).scalar_one()}
# endregion stats


@router.get("/{doc_id}", response_model=Detail)
def read(doc_id: int, owner: User, session: Database):
    return require_document(doc_id, owner, session)


@router.get("/{doc_id}/download")
def download(doc_id: int, owner: User, session: Database):
    record = require_document(doc_id, owner, session)
    return Response(record.body, media_type="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="doc-{doc_id}.txt"'})


@router.delete("/{doc_id}", status_code=204)
def remove(doc_id: int, owner: User, session: Database) -> Response:
    with session.begin():
        result = session.execute(delete(Document).where(
            Document.id == doc_id, Document.owner == owner
        ))
        if not result.rowcount:
            raise HTTPException(404, "文档不存在")
    return Response(status_code=204)
