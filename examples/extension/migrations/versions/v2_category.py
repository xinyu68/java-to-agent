"""给旧记录一个可解释的分类，降级会丢失自定义分类。"""

import sqlalchemy as sa
from alembic import op

revision = "docs_02"
down_revision = "docs_01"


def upgrade():
    op.add_column(
        "lab_documents",
        sa.Column("category", sa.String(32), nullable=False, server_default="general"),
    )


def downgrade():
    with op.batch_alter_table("lab_documents") as batch:
        batch.drop_column("category")
