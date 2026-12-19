"""第一版文档表。历史迁移保留当时的列定义。"""

import sqlalchemy as sa
from alembic import op

revision = "docs_01"
down_revision = None


def upgrade():
    op.create_table(
        "lab_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant", sa.String(40), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.UniqueConstraint("tenant", "title", name="uq_lab_title"),
    )


def downgrade():
    op.drop_table("lab_documents")
