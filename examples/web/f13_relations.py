"""固定两条父记录，换加载方式，用事件数 SELECT。"""

from sqlalchemy import ForeignKey, create_engine, event, select
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    selectinload,
)


# region models
class Base(DeclarativeBase):
    pass


class Book(Base):
    __tablename__ = "book"
    id: Mapped[int] = mapped_column(primary_key=True)
    parts: Mapped[list["Part"]] = relationship(order_by="Part.id")


class Part(Base):
    __tablename__ = "part"
    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("book.id"))


# endregion models


# region page
def page(engine, eager, after=0):
    query = select(Book).where(Book.id > after).order_by(Book.id).limit(2)
    if eager:
        query = query.options(selectinload(Book.parts))
    with Session(engine) as db:
        return [(book.id, [p.id for p in book.parts]) for book in db.scalars(query)]


# endregion page


def verify():
    engine = create_engine("sqlite://")
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db, db.begin():
            db.add_all([Book(id=1, parts=[Part(id=11), Part(id=12)]), Book(id=2), Book(id=3)])
        statements = []

        @event.listens_for(engine, "before_cursor_execute")
        def count(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        for eager in (False, True):
            statements.clear()
            rows = page(engine, eager)
            print(eager, rows, len(statements))
            assert rows == [(1, [11, 12]), (2, [])]
            assert len(statements) == (2 if eager else 3)
        assert page(engine, True, after=2) == [(3, [])]
    finally:
        engine.dispose()


if __name__ == "__main__":
    verify()
