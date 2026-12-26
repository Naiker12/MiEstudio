"""Agrega slide_assets, attachments, brand_kits.forbidden_phrases y projects.trashed_at.

Revision ID: 0003_fase3_content
Revises: 0002_sources_and_learning
Create Date: 2026-12-26 12:15:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_fase3_content"
down_revision: Union[str, None] = "0002_sources_and_learning"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    brand_cols = {c["name"] for c in inspector.get_columns("brand_kits")}
    with op.batch_alter_table("brand_kits") as batch_op:
        if "forbidden_phrases" not in brand_cols:
            batch_op.add_column(
                sa.Column("forbidden_phrases", sa.Text(), nullable=False, server_default="")
            )

    project_cols = {c["name"] for c in inspector.get_columns("projects")}
    with op.batch_alter_table("projects") as batch_op:
        if "trashed_at" not in project_cols:
            batch_op.add_column(sa.Column("trashed_at", sa.DateTime(timezone=True), nullable=True))
            batch_op.create_index("ix_projects_trashed_at", ["trashed_at"])

    if "slide_assets" not in existing_tables:
        op.create_table(
            "slide_assets",
            sa.Column(
                "slide_id",
                sa.String(64),
                sa.ForeignKey("slides.id", ondelete="CASCADE"),
                primary_key=True,
                nullable=False,
            ),
            sa.Column(
                "asset_id",
                sa.String(64),
                sa.ForeignKey("assets.id", ondelete="CASCADE"),
                primary_key=True,
                nullable=False,
            ),
            sa.Column("start_s", sa.Float(), nullable=False, server_default="0.0"),
        )
        op.create_index("ix_slide_assets_asset_id", "slide_assets", ["asset_id"])

    if "attachments" not in existing_tables:
        op.create_table(
            "attachments",
            sa.Column("id", sa.String(64), primary_key=True, nullable=False),
            sa.Column(
                "project_id",
                sa.String(64),
                sa.ForeignKey("projects.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("original_name", sa.String(512), nullable=False),
            sa.Column("mime_type", sa.String(128), nullable=False, server_default="image/jpeg"),
            sa.Column("path", sa.Text(), nullable=False),
            sa.Column("sha256", sa.String(64), nullable=False),
            sa.Column("size", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_attachments_project_id", "attachments", ["project_id"])
        op.create_index("ix_attachments_sha256", "attachments", ["sha256"])


def downgrade() -> None:
    op.drop_table("attachments")
    op.drop_table("slide_assets")
    with op.batch_alter_table("projects") as batch_op:
        batch_op.drop_index("ix_projects_trashed_at")
        batch_op.drop_column("trashed_at")
    with op.batch_alter_table("brand_kits") as batch_op:
        batch_op.drop_column("forbidden_phrases")
