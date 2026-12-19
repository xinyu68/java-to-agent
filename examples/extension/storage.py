"""一个进程共用引擎，每个并发任务单独创建会话。"""

from pathlib import Path

from sqlalchemy import String, UniqueConstraint, select
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "lab_documents"
    __table_args__ = (UniqueConstraint("tenant", "title", name="uq_lab_title"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(32), server_default="general")


def database(target: Path | str):
    # Path 表示本机文件，工程实验传入 postgresql+psycopg 连接地址。
    url = (
        URL.create("sqlite+aiosqlite", database=str(target)) if isinstance(target, Path) else target
    )
    engine = create_async_engine(url, pool_size=2, max_overflow=0, pool_timeout=2)
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def save_batch(session: AsyncSession, tenant: str, titles: list[str]) -> list[int]:
    async with session.begin():
        rows = [Document(tenant=tenant, title=title) for title in titles]
        session.add_all(rows)
        await session.flush()
        ids = [row.id for row in rows]
    return ids


async def find_document(session: AsyncSession, tenant: str, doc_id: int):
    query = select(Document).where(Document.tenant == tenant, Document.id == doc_id)
    return await session.scalar(query)
