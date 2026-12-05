"""pipeline v2 profiles / vocab / special requirements

Revision ID: 0013_pipeline_v2
Revises: 0012_integration_tasks
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_pipeline_v2"
down_revision: str | None = "0012_integration_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "extraction_profiles",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("source_files", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", "version", name="uq_extraction_profiles_name_version"),
    )
    op.create_index("ix_extraction_profiles_name", "extraction_profiles", ["name"])
    op.create_index("ix_extraction_profiles_status", "extraction_profiles", ["status"])

    op.create_table(
        "vocab_categories",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=128), nullable=False),
        sa.Column("canonical_name", sa.String(length=128), nullable=False),
        sa.Column("family", sa.String(length=64), nullable=False),
        sa.Column("aliases", sa.Text(), nullable=False),
        sa.Column("fields", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"], ["extraction_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "profile_id", "category", name="uq_vocab_categories_profile_category"
        ),
    )
    op.create_index("ix_vocab_categories_profile_id", "vocab_categories", ["profile_id"])
    op.create_index("ix_vocab_categories_category", "vocab_categories", ["category"])

    op.create_table(
        "vocab_items",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("item", sa.String(length=256), nullable=False),
        sa.Column("category", sa.String(length=128), nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=False),
        sa.Column("aliases", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"], ["extraction_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vocab_items_profile_id", "vocab_items", ["profile_id"])
    op.create_index("ix_vocab_items_item", "vocab_items", ["item"])

    op.create_table(
        "vocab_methods",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("method", sa.String(length=512), nullable=False),
        sa.Column("aliases", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"], ["extraction_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vocab_methods_profile_id", "vocab_methods", ["profile_id"])
    op.create_index("ix_vocab_methods_method", "vocab_methods", ["method"])

    op.create_table(
        "special_requirements",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=128), nullable=False),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["profile_id"], ["extraction_profiles.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_special_requirements_profile_id", "special_requirements", ["profile_id"]
    )
    op.create_index("ix_special_requirements_category", "special_requirements", ["category"])
    op.create_index("ix_special_requirements_stage", "special_requirements", ["stage"])

    op.create_table(
        "run_config_snapshots",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("profile_id", sa.String(length=64), nullable=False),
        sa.Column("profile_version", sa.String(length=32), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("snapshot", sa.Text(), nullable=False),
        sa.Column("pipeline_task_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("run_id"),
    )


def downgrade() -> None:
    op.drop_table("run_config_snapshots")
    op.drop_index("ix_special_requirements_stage", table_name="special_requirements")
    op.drop_index("ix_special_requirements_category", table_name="special_requirements")
    op.drop_index("ix_special_requirements_profile_id", table_name="special_requirements")
    op.drop_table("special_requirements")
    op.drop_index("ix_vocab_methods_method", table_name="vocab_methods")
    op.drop_index("ix_vocab_methods_profile_id", table_name="vocab_methods")
    op.drop_table("vocab_methods")
    op.drop_index("ix_vocab_items_item", table_name="vocab_items")
    op.drop_index("ix_vocab_items_profile_id", table_name="vocab_items")
    op.drop_table("vocab_items")
    op.drop_index("ix_vocab_categories_category", table_name="vocab_categories")
    op.drop_index("ix_vocab_categories_profile_id", table_name="vocab_categories")
    op.drop_table("vocab_categories")
    op.drop_index("ix_extraction_profiles_status", table_name="extraction_profiles")
    op.drop_index("ix_extraction_profiles_name", table_name="extraction_profiles")
    op.drop_table("extraction_profiles")
