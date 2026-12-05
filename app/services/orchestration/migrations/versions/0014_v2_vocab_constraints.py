"""drop vocab item/method unique constraints (同名跨类别合法)

Revision ID: 0014_v2_vocab_constraints
Revises: 0013_pipeline_v2
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0014_v2_vocab_constraints"
down_revision: str | None = "0013_pipeline_v2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _drop_if_exists(table: str, name: str) -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    names = {c.get("name") for c in insp.get_unique_constraints(table)}
    if name in names:
        op.drop_constraint(name, table, type_="unique")


def upgrade() -> None:
    _drop_if_exists("vocab_items", "uq_vocab_items_profile_item")
    _drop_if_exists("vocab_methods", "uq_vocab_methods_profile_method")


def downgrade() -> None:
    op.create_unique_constraint(
        "uq_vocab_items_profile_item", "vocab_items", ["profile_id", "item"]
    )
    op.create_unique_constraint(
        "uq_vocab_methods_profile_method", "vocab_methods", ["profile_id", "method"]
    )
