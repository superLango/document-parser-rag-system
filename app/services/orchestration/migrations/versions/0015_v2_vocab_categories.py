"""vocab item/method categories（以 V2 流程为准的多类别归属）

Revision ID: 0015_v2_vocab_categories
Revises: 0014_v2_vocab_constraints
Create Date: 2026-12-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_v2_vocab_categories"
down_revision: str | None = "0014_v2_vocab_constraints"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "vocab_items",
        sa.Column("categories", sa.Text(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "vocab_methods",
        sa.Column("categories", sa.Text(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("vocab_methods", "categories")
    op.drop_column("vocab_items", "categories")
