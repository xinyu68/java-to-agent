"""相同输入，两种提交位置。每次比较都从一张新的空表开始。"""

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError


def observe(together):
    engine = create_engine("sqlite://")
    insert = text("INSERT INTO docs (title) VALUES (:title)")
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE docs (title TEXT UNIQUE)"))
        try:
            if together:
                with engine.begin() as conn:
                    for title in ["A", "A"]:
                        conn.execute(insert, {"title": title})
            else:
                for title in ["A", "A"]:
                    with engine.begin() as conn:
                        conn.execute(insert, {"title": title})
        except IntegrityError:
            print("第二次插入冲突")
        with engine.connect() as conn:
            print("剩余标题", list(conn.scalars(text("SELECT title FROM docs"))))
    finally:
        engine.dispose()


if __name__ == "__main__":
    observe(True)
    observe(False)
