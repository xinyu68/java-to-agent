"""把 Alembic 命令接到当前连接上，无需改 ini 或拼接数据库密码。"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine


def apply(connection: Connection, revision: str, *, rollback: bool):
    config = Config()
    folder = Path(__file__).with_name("migrations")
    config.set_main_option("script_location", str(folder).replace("%", "%%"))
    config.attributes["connection"] = connection
    operation = command.downgrade if rollback else command.upgrade
    operation(config, revision)


async def migrate(engine: AsyncEngine, revision: str = "head", *, rollback: bool = False):
    async with engine.begin() as conn:
        await conn.run_sync(apply, revision, rollback=rollback)
