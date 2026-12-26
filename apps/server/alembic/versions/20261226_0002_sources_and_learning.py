"""Agrega tablas sources y brand_rules y columnas source_id/published_at en projects.

Revision ID: 0002_sources_and_learning
Revises: 0001_initial_schema
Create Date: 2026-12-26 11:55:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_sources_and_learning"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "sources" not in existing_tables:
        op.create_table(
            "sources",
            sa.Column("id", sa.String(64), primary_key=True, nullable=False),
            sa.Column("kind", sa.String(24), nullable=False, server_default="text"),
            sa.Column("title", sa.String(256), nullable=False, server_default="Fuente"),
            sa.Column("origin", sa.Text(), nullable=False, server_default=""),
            sa.Column("raw_text", sa.Text(), nullable=False, server_default=""),
            sa.Column("meta_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_sources_created_at", "sources", ["created_at"])

    if "brand_rules" not in existing_tables:
        op.create_table(
            "brand_rules",
            sa.Column("id", sa.String(64), primary_key=True, nullable=False),
            sa.Column(
                "brand_kit_id",
                sa.String(64),
                sa.ForeignKey("brand_kits.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("rule_key", sa.String(64), nullable=False, server_default="custom"),
            sa.Column("rule_text", sa.Text(), nullable=False),
            sa.Column("evidence", sa.Text(), nullable=False, server_default=""),
            sa.Column("status", sa.String(24), nullable=False, server_default="suggested"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_brand_rules_brand_kit_id", "brand_rules", ["brand_kit_id"])
        op.create_index("ix_brand_rules_status", "brand_rules", ["status"])

    project_cols = {c["name"] for c in inspector.get_columns("projects")}
    with op.batch_alter_table("projects") as batch_op:
        if "source_id" not in project_cols:
            batch_op.add_column(sa.Column("source_id", sa.String(64), nullable=True))
            batch_op.create_index("ix_projects_source_id", ["source_id"])
        if "published_at" not in project_cols:
            batch_op.add_column(sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_index("ix_projects_source_id")
        batch_op.drop_column("source_id")
        batch_op.drop_column("published_at")
    op.drop_table("brand_rules")
    op.drop_table("sources")
