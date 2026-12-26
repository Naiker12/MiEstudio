"""Agrega columna projects.scheduled_at para calendario de publicaciones."""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0005_fase5_extras"
down_revision = "0004_fase4_design"
branch_labels = None
depends_on = None


def _column_exists(conn: sa.Connection, table: str, column: str) -> bool:
    rows = conn.execute(sa.text(f"PRAGMA table_info({table})")).fetchall()
    return any(r[1] == column for r in rows)


def upgrade() -> None:
    conn = op.get_bind()
    if not _column_exists(conn, "projects", "scheduled_at"):
        with op.batch_alter_table("projects") as batch:
            batch.add_column(sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True))
            batch.create_index("ix_projects_scheduled_at", ["scheduled_at"], unique=False)


def downgrade() -> None:
    conn = op.get_bind()
    if _column_exists(conn, "projects", "scheduled_at"):
        with op.batch_alter_table("projects") as batch:
            batch.drop_index("ix_projects_scheduled_at")
            batch.drop_column("scheduled_at")
