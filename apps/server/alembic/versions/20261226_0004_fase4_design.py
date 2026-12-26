"""Agrega tabla templates y columna projects.template_id para plantillas y estilos."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0004_fase4_design"
down_revision = "0003_fase3_content"
branch_labels = None
depends_on = None


def _table_exists(conn: sa.Connection, name: str) -> bool:
    row = conn.execute(
        sa.text("SELECT 1 FROM sqlite_master WHERE type='table' AND name=:n"),
        {"n": name},
    ).first()
    return row is not None


def _column_exists(conn: sa.Connection, table: str, column: str) -> bool:
    rows = conn.execute(sa.text(f"PRAGMA table_info({table})")).fetchall()
    return any(r[1] == column for r in rows)


def upgrade() -> None:
    conn = op.get_bind()

    if not _column_exists(conn, "projects", "template_id"):
        with op.batch_alter_table("projects") as batch:
            batch.add_column(sa.Column("template_id", sa.String(length=64), nullable=True))
            batch.create_index("ix_projects_template_id", ["template_id"], unique=False)

    if not _table_exists(conn, "templates"):
        op.create_table(
            "templates",
            sa.Column("id", sa.String(length=64), primary_key=True),
            sa.Column("name", sa.String(length=128), nullable=False),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("category", sa.String(length=48), nullable=False, server_default="completa"),
            sa.Column("format", sa.String(length=16), nullable=False, server_default="4:5"),
            sa.Column("style_name", sa.String(length=128), nullable=False, server_default="Collage de recortes"),
            sa.Column("definition_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("thumbnail_path", sa.Text(), nullable=True),
            sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_templates_category", "templates", ["category"], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    if _table_exists(conn, "templates"):
        op.drop_index("ix_templates_category", table_name="templates")
        op.drop_table("templates")
    if _column_exists(conn, "projects", "template_id"):
        with op.batch_alter_table("projects") as batch:
            batch.drop_index("ix_projects_template_id")
            batch.drop_column("template_id")
