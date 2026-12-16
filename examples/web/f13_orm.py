from sqlalchemy import String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(80))


engine = create_engine("sqlite://")
Base.metadata.create_all(engine)

with Session(engine) as session, session.begin():
    doc = Document(title="接口规范")
    session.add(doc)
    session.flush()
    print("生成编号", doc.id)

with Session(engine) as session:
    statement = select(Document).where(Document.title.contains("接口", autoescape=True))
    print([row.title for row in session.scalars(statement)])
engine.dispose()
