"""仅供本实验使用的在线迁移环境，外层负责连接和事务。"""

from alembic import context

connection = context.config.attributes["connection"]
context.configure(connection=connection)
with context.begin_transaction():
    context.run_migrations()
